import html
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

from weatherdisplay.settings import LOOKS, MAX_PERIODS, Settings

PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Weather Display</title>
<style>
body{{font-family:sans-serif;max-width:28em;margin:1.5em auto;padding:0 1em}}
.status{{padding:.6em;border-radius:.4em;background:{bg};color:#fff;text-align:center}}
fieldset{{margin:1em 0;border:1px solid #ccc;border-radius:.4em}}
label{{display:block;margin:.5em 0}} input[type=number]{{width:4.5em}}
button{{padding:.5em 1.2em;margin:.5em .5em .5em 0}}
.err{{color:#b00}} .hint{{color:#666;font-size:.9em}}
</style></head><body>
<h2>&#9925; Weather Display</h2>
<p class="status">Display is currently {status}</p>
{error}
<form method="post" action="/save">
<fieldset><legend>When</legend>
{mode}
<p>Active periods:</p>
{period_rows}
<p class="hint">Leave a row empty to not use it. A period can run past midnight.</p>
</fieldset>
<fieldset><legend>Brightness</legend>
<label>Normal <input type="range" name="brightness" min="5" max="100" value="{brightness}"
 oninput="bv.textContent=this.value+'%'"> <span id="bv">{brightness}%</span></label>
<label>Dimmed <input type="range" name="night_brightness" min="5" max="100" value="{night_brightness}"
 oninput="nv.textContent=this.value+'%'"> <span id="nv">{night_brightness}%</span></label>
{dim}
<label>Times: from <input type="time" name="dim_start" value="{dim_start}">
 to <input type="time" name="dim_end" value="{dim_end}"></label>
</fieldset>
<fieldset><legend>Look</legend>
<label>Weather icons {icons}</label>
<label>Show each animation for <input type="number" name="scene_seconds" min="3" max="30" value="{scene_seconds}"> seconds</label>
<label>Weather text {text}</label>
<label>Change between items with {transitions}</label>
<label><input type="checkbox" name="seasonal" {c_seasonal}> Seasonal extras (Christmas, fireworks, Halloween)</label>
<label><input type="checkbox" name="graph" {c_graph}> Next 24 hours graph</label>
</fieldset>
<button type="submit">Save</button>
</form>
<form method="post" action="/look">
<button name="look" value="original">Original look</button>
<button name="look" value="eyecandy">All the eye candy</button>
<p class="hint">These set everything under Look in one go. They don't change the times or brightness.</p>
</form>
<form method="post" action="/preview">
<fieldset><legend>Try one out</legend>
<select name="scene">{previews}</select> <button type="submit">Show it now</button>
</fieldset>
</form>
</body></html>"""

LABELS = {
    "mode": {"on": "Always on", "auto": "Follow the active periods", "off": "Always off"},
    "dim": {"sun": "Dim from sunset to sunrise", "times": "Dim between the times below", "off": "Don't dim"},
    "icons": {"animated": "Animated", "classic": "Original (still)"},
    "text": {"temperature": "Coloured by temperature", "rainbow": "Rainbow (original)"},
    "transitions": {"random": "A random effect", "fade": "Fade", "wipe": "Wipe", "dissolve": "Dissolve",
                    "none": "Nothing (original)"},
}


def _radios(name, current):
    return "\n".join('<label><input type="radio" name="%s" value="%s"%s> %s</label>' % (
        name, v, " checked" if v == current else "", html.escape(label)) for v, label in LABELS[name].items())


def _select(name, current):
    return '<select name="%s">%s</select>' % (name, "".join('<option value="%s"%s>%s</option>' % (
        v, " selected" if v == current else "", html.escape(label)) for v, label in LABELS[name].items()))


def _periods_from_form(form):
    periods = []
    for i in range(1, MAX_PERIODS + 1):
        start = form.get("start%d" % i, [""])[0].strip()
        end = form.get("end%d" % i, [""])[0].strip()
        if not start and not end:
            continue
        if not start or not end:
            raise ValueError("period %d needs both a start and an end time" % i)
        periods.append({"start": start, "end": end})
    return periods


def make_handler(settings: Settings, previews):
    class Handler(BaseHTTPRequestHandler):
        timeout = 30

        def _send(self, code, body, ctype="text/html; charset=utf-8"):
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _page(self, error="", code=200):
            s = settings.state()
            rows = []
            for i in range(MAX_PERIODS):
                p = s["periods"][i] if i < len(s["periods"]) else {"start": "", "end": ""}
                rows.append('<label>%d. From <input type="time" name="start%d" value="%s"> '
                            'to <input type="time" name="end%d" value="%s"></label>'
                            % (i + 1, i + 1, p["start"], i + 1, p["end"]))
            self._send(code, PAGE.format(
                status=("ON" + (", dimmed" if s["dimmed"] else "")) if s["active"] else "OFF",
                bg="#2a7" if s["active"] else "#777",
                error='<p class="err">%s</p>' % html.escape(error) if error else "",
                period_rows="".join(rows),
                mode=_radios("mode", s["mode"]), dim=_radios("dim", s["dim"]),
                icons=_select("icons", s["icons"]), text=_select("text", s["text"]),
                transitions=_select("transitions", s["transitions"]),
                c_seasonal="checked" if s["seasonal"] else "", c_graph="checked" if s["graph"] else "",
                previews="".join("<option>%s</option>" % html.escape(n) for n in previews),
                **{k: s[k] for k in ("brightness", "night_brightness", "dim_start", "dim_end", "scene_seconds")}))

        def do_GET(self):
            if self.path == "/api/status":
                self._send(200, json.dumps(settings.state()), "application/json")
            elif self.path == "/":
                self._page()
            else:
                self._send(404, "Not found", "text/plain")

        def do_POST(self):
            try:
                length = min(max(int(self.headers.get("Content-Length", 0)), 0), 16384)
                form = parse_qs(self.rfile.read(length).decode())
                get = lambda k: form.get(k, [""])[0]
                if self.path == "/save":
                    plain = ("mode", "brightness", "night_brightness", "dim", "dim_start", "dim_end", "icons",
                             "scene_seconds", "text", "transitions")
                    settings.update(periods=_periods_from_form(form), seasonal="seasonal" in form,
                                    graph="graph" in form, **{k: get(k) for k in plain})
                elif self.path == "/look" and get("look") in LOOKS:
                    settings.update(**LOOKS[get("look")])
                elif self.path == "/preview" and get("scene") in previews:
                    settings.show_preview(get("scene"))
                else:
                    self._send(404, "Not found", "text/plain")
                    return
            except ValueError as e:
                self._page(str(e), 400)
                return
            self.send_response(303)
            self.send_header("Location", "/")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    return Handler


class WebServer(ThreadingHTTPServer):
    daemon_threads = True  # a stuck browser connection must never stop the program exiting


def start_web_server(settings: Settings, previews, port=8080, host="0.0.0.0"):
    """Start the web page in a background thread."""
    server = WebServer((host, port), make_handler(settings, list(previews)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
