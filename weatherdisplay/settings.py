import json
import os
import threading
from datetime import datetime, time
from pathlib import Path

MAX_PERIODS = 4

CHOICES = {
    "mode": ("on", "auto", "off"),
    "dim": ("sun", "times", "off"),
    "icons": ("animated", "classic"),
    "text": ("temperature", "rainbow"),
    "transitions": ("random", "fade", "wipe", "dissolve", "none"),
}
RANGES = {"brightness": (5, 100), "night_brightness": (5, 100), "scene_seconds": (3, 30)}

DEFAULTS = {
    "mode": "on",               # on = always on, auto = follow the active periods, off = always off
    "periods": [{"start": "07:00", "end": "23:00"}],   # when it is on in "auto" mode
    "brightness": 50,           # percent
    "dim": "sun",               # dim from sunset to sunrise ("sun"), between two times ("times") or never ("off")
    "dim_start": "21:00",
    "dim_end": "07:00",
    "night_brightness": 20,     # percent, while dimmed
    "icons": "animated",
    "scene_seconds": 6,         # how long each animation is shown for
    "text": "temperature",      # colour of the weather text
    "transitions": "random",
    "seasonal": True,           # Christmas tree, fireworks and pumpkin at the right time of year
    "graph": True,              # the next 24 hours
}

# The two buttons on the web page.
LOOKS = {
    "original": {"icons": "classic", "text": "rainbow", "transitions": "none", "seasonal": False, "graph": False},
    "eyecandy": {"icons": "animated", "text": "temperature", "transitions": "random", "seasonal": True, "graph": True},
}


def parse_hhmm(value) -> time:
    return datetime.strptime(str(value).strip(), "%H:%M").time()


def in_period(t: time, start: time, end: time) -> bool:
    if start < end:
        return start <= t < end
    return t >= start or t < end  # runs past midnight


def _clean_periods(periods):
    cleaned = []
    for p in periods:
        start, end = parse_hhmm(p["start"]), parse_hhmm(p["end"])
        if start == end:
            raise ValueError("a period's start and end times must be different")
        cleaned.append({"start": start.strftime("%H:%M"), "end": end.strftime("%H:%M")})
    if not cleaned:
        raise ValueError("at least one active period is needed")
    if len(cleaned) > MAX_PERIODS:
        raise ValueError("at most %d active periods" % MAX_PERIODS)
    return cleaned


def _clean(key, value):
    """Check one setting and return it tidied up. Raises ValueError."""
    name = key.replace("_", " ")
    if key in CHOICES:
        if value not in CHOICES[key]:
            raise ValueError("%s must be one of: %s" % (name, ", ".join(CHOICES[key])))
        return value
    if key in RANGES:
        lo, hi = RANGES[key]
        try:
            value = int(value)
        except (TypeError, ValueError):
            raise ValueError("%s must be a whole number" % name)
        if not lo <= value <= hi:
            raise ValueError("%s must be between %d and %d" % (name, lo, hi))
        return value
    if key == "periods":
        try:
            return _clean_periods(value)
        except (KeyError, TypeError) as e:
            raise ValueError("bad active period: %s" % e)
    if key in ("dim_start", "dim_end"):
        try:
            return parse_hhmm(value).strftime("%H:%M")
        except ValueError:
            raise ValueError("%s must be a time such as 21:00" % name)
    return bool(value)


class Settings:
    """
    Everything that can be changed from the web page. Kept in a small JSON file so it survives a restart.

    `version` goes up on every change, which is how the display notices and starts again with the new
    settings. `preview` is the name of a scene that has been asked for from the web page.
    """

    def __init__(self, path):
        self.path = Path(path)
        self._lock = threading.RLock()
        self.version = 0
        self.preview = None
        self.changed = threading.Event()
        self.sun = None  # (sunrise, sunset) as times of day, filled in from the weather
        self._values = dict(DEFAULTS)
        try:
            saved = json.loads(self.path.read_text())
        except FileNotFoundError:
            return
        except (OSError, ValueError) as e:
            print("Can't read %s, using the defaults: %s" % (self.path, e), flush=True)
            return
        for key, value in saved.items() if isinstance(saved, dict) else ():
            if key in DEFAULTS:
                try:
                    self._values[key] = _clean(key, value)
                except ValueError as e:
                    print("Ignoring a bad setting in %s: %s" % (self.path, e), flush=True)

    def __getattr__(self, name):
        # allows settings.mode, settings.brightness ...
        if name in DEFAULTS:
            return self._values[name]
        raise AttributeError(name)

    def update(self, **changes):
        """Change some settings and save them. Raises ValueError, and changes nothing, if any are invalid."""
        with self._lock:
            values = dict(self._values)
            for key, value in changes.items():
                if key not in DEFAULTS:
                    raise ValueError("unknown setting: %s" % key)
                values[key] = _clean(key, value)
            self._values = values
            self._bump()
            tmp = self.path.with_suffix(".tmp")
            try:
                tmp.write_text(json.dumps(values, indent=2))
                os.replace(tmp, self.path)
            except OSError as e:
                raise ValueError("the change is working but could not be saved: %s" % e)

    def show_preview(self, name):
        with self._lock:
            self.preview = name
            self._bump()

    def take_preview(self):
        with self._lock:
            name, self.preview = self.preview, None
            return name

    def _bump(self):
        self.version += 1
        self.changed.set()

    def is_active(self, now=None) -> bool:
        if self.mode != "auto":
            return self.mode == "on"
        t = (now or datetime.now()).time()
        return any(in_period(t, parse_hhmm(p["start"]), parse_hhmm(p["end"])) for p in self.periods)

    def is_dimmed(self, now=None) -> bool:
        if self.dim == "off":
            return False
        if self.dim == "sun":
            if not self.sun:
                return False  # not known until the first weather has arrived
            sunrise, sunset = self.sun
            start, end = sunset, sunrise
        else:
            start, end = parse_hhmm(self.dim_start), parse_hhmm(self.dim_end)
        return in_period((now or datetime.now()).time(), start, end)

    def level(self, now=None) -> float:
        """Brightness to use right now, 0 to 1."""
        if self.is_dimmed(now):
            return min(self.night_brightness, self.brightness) / 100
        return self.brightness / 100

    def state(self) -> dict:
        d = json.loads(json.dumps(self._values))
        d["active"], d["dimmed"] = self.is_active(), self.is_dimmed()
        return d
