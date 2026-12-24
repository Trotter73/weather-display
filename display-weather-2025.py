import colorsys
import os
import signal
import sys
import time
import decimal
import math
import requests as rq
import unicornhathd
from io import BytesIO
from datetime import datetime, timedelta

try:
    import portolan
except ImportError:
    sys.exit('This script requires the portolan module\nInstall with: sudo pip install portolan')

try:
    from PIL import Image, ImageDraw, ImageFont, ImageOps
except ImportError:
    sys.exit('This script requires the pillow module\nInstall with: sudo pip install pillow')

try:
    import feedparser
except ImportError:
    sys.exit('This script requires the feedparser module\nInstall with: sudo pip install feedparser')


api_key = "YOUR OPENWEATHERMAP API KY HERE"

disp_units = "metric"

# Wind speed units: "mph", "km/h" or "m/s". (OpenWeatherMap sends m/s when disp_units is "metric".)
wind_units = "mph"

# From this hour (24h clock) the forecast shown is tomorrow's rather than what is left of today's.
tomorrow_from_hour = 18

# How often to fetch new data, and how soon to try again if that failed (seconds).
refresh_time = 6 * 60
retry_time = 60

# Stop showing weather that is older than this, if it can't be updated (seconds).
max_age = 2 * 60 * 60

# Enter your lattitue & longitude here, for weather and moon phase functions.
latitude = 51
longitude = 0

# You should be able to change this to any RSS feed, but it will only pick the latest entry in that feed.
news_feed = "https://feeds.bbci.co.uk/news/rss.xml?edition=uk"

spacer = "* * * * * *"

# The moon icons live next to this script, wherever it is started from.
ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")

dec = decimal.Decimal

# Choose a font.
#
# Use sudo apt install fontconfig & `fc-list` to show a list of installed fonts on your system,
# or `ls /usr/share/fonts/` and explore.
FONT = ('/usr/share/fonts/truetype/roboto/unhinted/RobotoTTF/Roboto-Medium.ttf', 10)
##FONT = ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 10)
#
# sudo apt install fonts-freefont-ttf
# FONT = ('/usr/share/fonts/truetype/freefont/FreeSansBold.ttf', 12)
#
# sudo apt install fonts-roboto
# FONT = ('/usr/share/fonts/truetype/roboto/Roboto-Bold.ttf', 10)

def fetch(url, params=None):
    """Get a URL, returning None (and saying why) rather than raising if it fails."""
    name = url.split("?")[0]
    try:
        resp = rq.get(url, params=params, timeout=10)
    except rq.RequestException as e:
        # Only print the type of error, the full message includes the API key.
        print(f"Failed to get {name}: {type(e).__name__}", flush=True)
        return None
    if not resp.ok:
        hint = " (check your API key)" if resp.status_code == 401 else ""
        print(f"Failed to get {name}: HTTP {resp.status_code}{hint}", flush=True)
        return None
    return resp

def compass(wind):
    # The direction is sometimes missing from the data.
    return portolan.point(wind['deg']) if 'deg' in wind else ""

def wind_text(speed):
    if disp_units == "imperial":
        ms = speed / 2.23694  # OpenWeatherMap sends mph for imperial
    else:
        ms = speed
    factor = {"mph": 2.23694, "km/h": 3.6, "m/s": 1}[wind_units]
    return f"{ms * factor:0.0f} {wind_units}"

def get_weather(api_key, lat, lon, units=disp_units):
    """Returns (current, forecast), either can be None if it could not be fetched."""
    params = {'lat': lat, 'lon': lon, 'appid': api_key, 'units': units}
    base = "https://api.openweathermap.org/data/2.5/"
    current = forecast = None

    resp = fetch(base + "weather", params)
    if resp:
        try:
            data = resp.json()
            current = {
                'temp': data['main']['temp'],
                'feels_like': data['main']['feels_like'],
                'humidity': data['main']['humidity'],
                'wind': data['wind']['speed'],
                'wind_direction': compass(data['wind']),
                'description': data['weather'][0]['description'],
                'icon': data['weather'][0]['icon'],
                'sunrise': local_time(data['sys'].get('sunrise')),
                'sunset': local_time(data['sys'].get('sunset'))
            }
        except (ValueError, KeyError, IndexError) as e:
            print(f"Unexpected current weather data: {e!r}", flush=True)

    resp = fetch(base + "forecast", params)
    if resp:
        try:
            forecast = pick_forecast(resp.json()['list'])
        except (ValueError, KeyError, IndexError) as e:
            print(f"Unexpected forecast data: {e!r}", flush=True)

    return current, forecast

def local_time(tposix):
    return datetime.fromtimestamp(tposix).strftime('%H:%M') if tposix else "N/A"

def pick_forecast(entries):
    """Pick the warmest 3 hour slot of today, or of tomorrow in the evening."""
    now = datetime.now()
    day = "Today"
    slots = [fc for fc in entries if datetime.fromtimestamp(fc['dt']).date() == now.date()]
    if not slots or now.hour >= tomorrow_from_hour:
        day = "Tomorrow"
        tomorrow = (now + timedelta(days=1)).date()
        slots = [fc for fc in entries if datetime.fromtimestamp(fc['dt']).date() == tomorrow]
    if not slots:
        return None

    fc = max(slots, key=lambda l: l['main']['temp'])
    return {
        'day': day,
        'temp': fc['main']['temp'],
        'wind': fc['wind']['speed'],
        'wind_direction': compass(fc['wind']),
        'description': fc['weather'][0]['description'],
        # The slot's icon can be a night one, but this is standing in for the whole day.
        'icon': fc['weather'][0]['icon'].replace('n', 'd'),
        'humidity': fc['main']['humidity']
    }

def get_latest_news():
    # Fetched with requests as feedparser has no timeout of its own, and could hang here forever.
    resp = fetch(news_feed)
    if resp:
        feed = feedparser.parse(resp.content)
        if feed.entries:
            return feed.entries[0].get('title')
    return None

# The code for this function was taken from here, http://inamidst.com/code/moonphase.py , 
# All credits to Sean B. Palmer, thanks.
def get_moon_phase(now=None):
    """Returns the current moon phase as a string."""
    if now is None:
        now = datetime.now()

    diff = now - datetime(2001, 1, 1)
    days = dec(diff.days) + (dec(diff.seconds) / dec(86400))
    lunations = dec("0.20439731") + (days * dec("0.03386319269"))
    pos = lunations % dec(1)

    index = (pos * dec(8)) + dec("0.5")
    index = math.floor(index)

    phases = {
        0: "New Moon",
        1: "Waxing Crescent",
        2: "First Quarter",
        3: "Waxing Gibbous",
        4: "Full Moon",
        5: "Waning Gibbous",
        6: "Last Quarter",
        7: "Waning Crescent"
    }

    #return phases[int(index) & 7], round(float(pos), 3)
    return phases[int(index) & 7]


def display_moon_image():
    """Fetches moon phase, selects corresponding icon, and opens the image."""
    moon_icons = {
        "New Moon": "new_moon.png",
        "Waxing Crescent": "waxing_crescent.png",
        "First Quarter": "first_quarter.png",
        "Waxing Gibbous": "waxing_gibbous.png",
        "Full Moon": "full_moon.png",
        "Waning Gibbous": "waning_gibbous.png",
        "Last Quarter": "last_quarter.png",
        "Waning Crescent": "waning_crescent.png"
    }

    try:
        moon_phase = get_moon_phase()  # Retrieve the moon phase
        icon_path = os.path.join(ICON_DIR, moon_icons.get(moon_phase, "default.png"))  # Get the corresponding icon
        return Image.open(icon_path)  # Open and return the image
    except Exception as e:
        print(f"Error loading moon image: {e}")
        return None  # Return None if an error occurs


icon_cache = {}

def get_icon(icon):
    """Get a weather icon by its OpenWeatherMap name, e.g. 10d. Each one is only downloaded once."""
    if icon not in icon_cache:
        resp = fetch(f"https://openweathermap.org/img/wn/{icon}@2x.png")
        if not resp:
            return None
        try:
            img = Image.open(BytesIO(resp.content)).convert('RGBA')
        except OSError as e:
            print(f"Bad icon {icon}: {e}", flush=True)
            return None
        # Put it on a black background, otherwise the see-through edges come out too bright.
        black = Image.new('RGBA', img.size, (0, 0, 0, 255))
        icon_cache[icon] = Image.alpha_composite(black, img).convert('RGB')
    return icon_cache[icon]

def show_image(img):
    unicornhathd.rotation(180)
    unicornhathd.brightness(0.5)
    width, height = unicornhathd.get_shape()
    for x in range(width):
        for y in range(height):
            r, g, b = img.getpixel((y, x))
            unicornhathd.set_pixel(x, y, r, g, b)
    unicornhathd.show()

def display_icon(img):
    if img is None:
        return
    show_image(ImageOps.fit(img, unicornhathd.get_shape(), bleed=0.15))
    time.sleep(4)

def display_micon(img):
    if img is None:
        return
    img = img.convert('RGB')
    # Stretch the contrast from the sky colour (top left corner) up to white. This has to be the same
    # for every phase, ImageOps.autocontrast makes the dark new moon as bright as a full one.
    lut = []
    for sky in img.getpixel((0, 0)):
        lut += [min(255, max(0, (v - sky) * 255 // (240 - sky))) for v in range(256)]
    img = img.point(lut)
    # Resize with high-quality resampling
    show_image(img.resize(unicornhathd.get_shape(), Image.Resampling.LANCZOS))
    time.sleep(4)

def current_text(current):
    return "    {} Temp: {} Feels Like: {} Wind: {} {} Humidity: {}% ".format(
        current['description'], round(current['temp']), round(current['feels_like']),
        wind_text(current['wind']), current['wind_direction'], current['humidity'])

def forecast_text(forecast):
    return "    {} High: {} Wind: {} {} Humidity: {}%".format(
        forecast['description'], round(forecast['temp']),
        wind_text(forecast['wind']), forecast['wind_direction'], forecast['humidity'])

def display_date_time():
    now = datetime.now().strftime(" %d %B %Y - %H:%M")
    return now

def display_text(TEXT, font=FONT):
    width, height = unicornhathd.get_shape()
    unicornhathd.rotation(90)
    unicornhathd.brightness(0.5)
    text_x = 1
    text_y = 2
    font_file, font_size = font
    font = ImageFont.truetype(font_file, font_size)
    text_bbox = font.getbbox(TEXT)
    text_width = text_bbox[2] - text_bbox[0]
    text_height = text_bbox[3] - text_bbox[1]
    text_width += width + text_x
    image = Image.new('RGB', (text_width, max(height, text_height)), (0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.text((text_x, text_y), TEXT, fill=(255, 255, 255), font=font)
    for scroll in range(text_width - width):
        for x in range(width):
            hue = (x + scroll) / float(text_width)
            br, bg, bb = [int(n * 255) for n in colorsys.hsv_to_rgb(hue, 1.0, 1.0)]
            for y in range(height):
                pixel = image.getpixel((x + scroll, y))
                r, g, b = [float(n / 255.0) for n in pixel]
                r = int(br * r)
                g = int(bg * g)
                b = int(bb * b)
                unicornhathd.set_pixel(width - 1 - x, y, r, g, b)
        unicornhathd.show()
        time.sleep(0.025)
    unicornhathd.off()

def show_cycle(current, forecast, news):
    """Run through everything once, leaving out whatever there is no data for."""
    display_text(display_date_time())
    time.sleep(1)
    display_text(spacer)
    if current:
        display_text("Current:-")
        time.sleep(0.5)
        display_icon(get_icon(current['icon']))
        display_text(current_text(current))
        display_text(spacer)
    if forecast:
        display_text(f"{forecast['day']}:-")
        time.sleep(0.5)
        display_icon(get_icon(forecast['icon']))
        display_text(forecast_text(forecast))
        display_text(spacer)
    if current:
        display_text(f" Sunrise: {current['sunrise']} Sunset: {current['sunset']} ")
        display_text(spacer)
    if not current and not forecast:
        display_text(" No weather data ")
        display_text(spacer)
    display_text(f" Moon Phase: {get_moon_phase()} ")
    time.sleep(0.5)
    display_micon(display_moon_image())
    display_text(spacer)
    if news:
        display_text(f" Latest News: {news} ")
        display_text(spacer)

def main():
    current = forecast = news = None
    current_at = forecast_at = next_fetch = 0
    while True:
        # monotonic() isn't upset by the clock being corrected, the Pi has no battery backed one.
        now = time.monotonic()
        if now >= next_fetch or next_fetch == 0:
            new_current, new_forecast = get_weather(api_key, latitude, longitude)
            # Keep the last good data if something failed, until it gets too old.
            if new_current:
                current, current_at = new_current, now
            elif now - current_at > max_age:
                current = None
            if new_forecast:
                forecast, forecast_at = new_forecast, now
            elif now - forecast_at > max_age:
                forecast = None
            news = get_latest_news() or news
            next_fetch = now + (refresh_time if new_current and new_forecast else retry_time)
        show_cycle(current, forecast, news)

def stop(signum, frame):
    # systemd (and kill) stop the script with SIGTERM, which Python doesn't treat like CTRL-C.
    # Turning it into a normal exit lets the display get switched off below.
    sys.exit(0)

if __name__ == "__main__":
    signal.signal(signal.SIGTERM, stop)
    try:
        main()
    except KeyboardInterrupt:
        print("Killed by CTRL-C")
    finally:
        unicornhathd.off()
