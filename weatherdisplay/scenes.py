"""
The animated scenes, each drawn 16x16.

Every scene is a function that returns another function, which is given the time in seconds since the
scene started and returns one frame: a 16x16x3 array of 0-255 colour values, [row][column][r, g, b].
"""
import math
from datetime import date

import numpy as np

SIZE = 16
Y, X = np.mgrid[0:SIZE, 0:SIZE].astype(float)
BELOW_CLOUD = (Y >= 4) * 1.0

DAY_SKY = (0, 10, 38)
NIGHT_SKY = (0, 0, 12)
GREY_SKY = (5, 8, 14)
WHITE = (235, 240, 255)
GREY = (105, 115, 135)
DARK = (50, 58, 75)
RAIN = (40, 110, 255)
SUN = (255, 175, 0)


# --- drawing helpers ---------------------------------------------------------------------------

def blank(colour=(0, 0, 0)):
    return np.zeros((SIZE, SIZE, 3)) + np.array(colour, float)

def paint(frame, mask, colour):
    """Blend a colour into the frame, mask says how much of it (0 to 1) each pixel gets."""
    mask = np.clip(mask, 0, 1)[..., None]
    frame *= 1 - mask
    frame += mask * np.array(colour, float)

def disc(x, y, r):
    return np.clip(r - np.hypot(X - x, Y - y) + 0.5, 0, 1)

def dots(xs, ys, w=1.0, h=1.0, level=1.0):
    """A mask with a soft dot at each position, which can sit between pixels so movement is smooth."""
    xs, ys = np.asarray(xs, float)[:, None, None], np.asarray(ys, float)[:, None, None]
    level = np.broadcast_to(np.asarray(level, float), (len(xs),))[:, None, None]
    m = np.clip(1 - np.abs(X - xs) / w, 0, 1) * np.clip(1 - np.abs(Y - ys) / h, 0, 1)
    return (m * level).max(axis=0)

def cloud(x, y, scale=1.0):
    m = disc(x - 3.2 * scale, y, 2.0 * scale)
    m = np.maximum(m, disc(x, y - 1.3 * scale, 2.8 * scale))
    m = np.maximum(m, disc(x + 3.2 * scale, y - 0.2 * scale, 2.2 * scale))
    return m * np.clip(y + 1.6 * scale - Y + 0.5, 0, 1)  # flat underneath


# --- parts used by several scenes --------------------------------------------------------------

def stars(rng, count=14):
    xs, ys = rng.integers(0, SIZE, count), rng.integers(0, SIZE, count)
    phase, speed = rng.uniform(0, 6.3, count), rng.uniform(1.0, 3.0, count)
    def draw(frame, t):
        level = 0.15 + 0.6 * (0.5 + 0.5 * np.sin(phase + speed * t)) ** 2
        for x, y, l in zip(xs, ys, level):
            frame[y, x] = np.maximum(frame[y, x], np.array((190, 205, 255)) * l)
    return draw

def draw_sun(frame, t, x, y, r):
    d, a = np.hypot(X - x, Y - y), np.arctan2(Y - y, X - x)
    reach = r + 2.6 + 0.6 * math.sin(t * 2)
    rays = np.clip(np.cos(a * 8 + t * 1.2) * 1.5, 0, 1) * np.clip(reach - d + 0.5, 0, 1) * (d > r + 0.8)
    paint(frame, rays * 0.75, (255, 110, 0))
    paint(frame, disc(x, y, r), SUN)
    paint(frame, disc(x, y, r * 0.55) * (0.5 + 0.2 * math.sin(t * 2)), (255, 230, 90))

def draw_moon(frame, x, y, r, phase):
    """The moon as it looks from the northern hemisphere, phase is 0 to 1 with 0.5 being full."""
    dx, dy = X - x, Y - y
    edge = math.cos(2 * math.pi * phase) * np.sqrt(np.clip(r * r - dy * dy, 0, None))
    lit = np.clip((dx - edge if phase < 0.5 else -dx - edge) + 0.5, 0, 1)
    body = disc(x, y, r)
    paint(frame, body, (22, 24, 34))
    paint(frame, body * lit, (225, 225, 205))

def sun_or_moon(frame, t, wx, x, y, r):
    if wx['night']:
        draw_moon(frame, x, y, r, wx['moon'])
    else:
        draw_sun(frame, t, x, y, r)

def falling(rng, count, speed, slant):
    """Positions of things that fall from the clouds and start again at the top."""
    x0, y0 = rng.uniform(0, SIZE + 4, count), rng.uniform(0, SIZE, count)
    v = speed * rng.uniform(0.8, 1.2, count)
    def at(t):
        dist = y0 + v * t
        y = dist % (SIZE + 2) - 1
        # A different column on each pass so it doesn't look like a loop.
        x = (x0 + (dist // (SIZE + 2)) * 7.3 + slant * y) % (SIZE + 4) - 2
        return x, y
    return at


# --- weather ------------------------------------------------------------------------------------

def clear(wx):
    twinkle = stars(np.random.default_rng(4), 18)
    def draw(t):
        if wx['night']:
            f = blank(NIGHT_SKY)
            twinkle(f, t)
            draw_moon(f, 7.5, 7.5, 5.0, wx['moon'])
        else:
            f = blank(DAY_SKY)
            draw_sun(f, t, 7.5, 7.5, 3.6)
        return f
    return draw

def some_clouds(wx, count=1):
    twinkle = stars(np.random.default_rng(6), 12)
    direction = -1 if wx['slant'] < 0 else 1
    def draw(t):
        f = blank(NIGHT_SKY if wx['night'] else DAY_SKY)
        if wx['night']:
            twinkle(f, t)
        sun_or_moon(f, t, wx, 9.5, 5.5, 3.3)
        shade = GREY if wx['night'] else WHITE
        for i in range(count):
            x = (4 + direction * t * (1.5 + i * 0.6) + i * 12) % 26 - 5
            paint(f, cloud(x, 11.5 - i * 5.5, 1.0 - i * 0.3), shade)
        return f
    return draw

def overcast(wx):
    direction = -1 if wx['slant'] < 0 else 1
    layers = [(3, 4, 0.8, 0.9, DARK), (15, 6, 1.0, 1.0, DARK), (8, 9, 1.6, 1.1, GREY), (21, 12, 2.2, 1.1, WHITE)]
    def draw(t):
        f = blank(GREY_SKY)
        for x, y, speed, scale, colour in layers:
            colour = tuple(c * 0.6 for c in colour) if wx['night'] else colour
            paint(f, cloud((x + direction * speed * t) % 27 - 5, y, scale), colour)
        return f
    return draw

def storm_cloud(frame, t, dark):
    paint(frame, cloud(11.5 + 0.7 * math.sin(t * 0.6), 3.2, 1.0), DARK)
    paint(frame, cloud(5.5 + 0.7 * math.sin(t * 0.5 + 2), 3.8, 1.15), GREY if dark else (170, 180, 200))

def rain(wx, count=None):
    if count is None:
        count = {0: 7, 1: 12, 2: 18, 3: 26}[wx['intensity']]
    drizzle = wx['kind'] == 'drizzle'
    drops = falling(np.random.default_rng(1), count, 9 if drizzle else 15, wx['slant'])
    def draw(t):
        f = blank(NIGHT_SKY if wx['night'] else GREY_SKY)
        x, y = drops(t)
        paint(f, dots(x, y, 0.9, 1.1 if drizzle else 2.2) * BELOW_CLOUD, RAIN)
        # A little splash as each drop lands.
        paint(f, dots(x, np.full(count, 15.0), 2.0, 0.9, np.clip(1 - np.abs(y - 15) / 1.5, 0, 1) * 0.7), (110, 170, 255))
        storm_cloud(f, t, wx['intensity'] >= 2)
        return f
    return draw

BOLTS = [[(9, 6), (8, 7), (7, 8), (8, 9), (9, 9), (8, 10), (7, 11), (6, 12), (6, 13)],
         [(5, 6), (5, 7), (6, 8), (7, 9), (6, 9), (5, 10), (6, 11), (7, 12), (8, 13)]]

def thunder(wx):
    under = rain(dict(wx, intensity=2, kind='rain'))
    def draw(t):
        f = under(t)
        n, since = divmod(t + 1.4, 2.4)
        # Two quick flickers then a rest, kept slow enough not to be a strobe.
        level = max(math.exp(-since * 7), 0.8 * math.exp(-(since - 0.4) * 7) if since > 0.4 else 0)
        f += np.array((60, 60, 85)) * level
        for x, y in BOLTS[int(n) % 2]:
            f[y, x] = f[y, x] * (1 - level) + np.array((255, 245, 150)) * level
        return f
    return draw

def draw_snow(rng, count, slant, top=1.0):
    flakes, sway = falling(rng, count, 3.2, slant * 0.6), rng.uniform(0, 6.3, count)
    def draw(frame, t):
        x, y = flakes(t)
        paint(frame, dots(x + 0.7 * np.sin(sway + t * 1.7), y) * top, WHITE)
    return draw

def snow(wx):
    fall = draw_snow(np.random.default_rng(2), {0: 9, 1: 14, 2: 22, 3: 28}[wx['intensity']], wx['slant'], BELOW_CLOUD)
    bumps = 0.35 * np.sin(np.arange(SIZE) * 0.9) + 0.25 * np.sin(np.arange(SIZE) * 2.1)
    def draw(t):
        f = blank(NIGHT_SKY if wx['night'] else (4, 8, 22))
        fall(f, t)
        depth = min(0.8 + t * 0.25, 3) + bumps
        paint(f, np.clip(Y - (SIZE - 0.5 - depth), 0, 1), (150, 170, 215))  # settles as it falls
        storm_cloud(f, t, False)
        return f
    return draw

def sleet(wx):
    drops = falling(np.random.default_rng(1), 9, 13, wx['slant'])
    fall = draw_snow(np.random.default_rng(2), 9, wx['slant'], BELOW_CLOUD)
    def draw(t):
        f = blank(NIGHT_SKY if wx['night'] else GREY_SKY)
        paint(f, dots(*drops(t), 0.9, 2.0) * BELOW_CLOUD, RAIN)
        fall(f, t)
        storm_cloud(f, t, False)
        return f
    return draw

def fog(wx, colour=(150, 160, 175)):
    def draw(t):
        f = blank(NIGHT_SKY if wx['night'] else GREY_SKY)
        for i in range(5):
            way = 1 if i % 2 else -1
            band = np.clip(1.3 - np.abs(Y - (1.5 + i * 3.2 + 0.4 * math.sin(t * 0.7 + i))), 0, 1)
            drift = 0.5 + 0.5 * np.sin(X * 0.42 + way * t * (0.9 + 0.2 * i) + i * 2)
            paint(f, band * (0.12 + 0.78 * drift), colour)
        return f
    return draw

def wind(wx):
    def draw(t):
        f = blank(GREY_SKY)
        for i, (y, speed, length) in enumerate([(2, 17, 6), (5, 23, 9), (8, 14, 5), (11, 20, 8), (14, 26, 10)]):
            head = (i * 9 + speed * t) % (SIZE + length + 6)
            trail = np.clip((X - (head - length)) / length, 0, 1) * (X <= head)
            paint(f, trail * (np.abs(Y - y - np.round(np.sin(X * 0.5 + i))) < 0.5), (150, 200, 220))
        return f
    return draw


# --- seasonal ------------------------------------------------------------------------------------

def christmas(wx):
    rng = np.random.default_rng(9)
    fall = draw_snow(rng, 12, 0.1)
    tree = np.zeros((SIZE, SIZE))
    for y, half in enumerate([0.5, 1.5, 2.5, 1.5, 2.5, 3.5, 4.5, 3.5, 4.5, 5.5, 6.5], start=2):
        tree[y] = np.abs(X[y] - 7.5) <= half
    trunk = (np.abs(X - 7.5) <= 0.5) & (Y >= 13) & (Y < 15)
    lights = [(7, 4), (9, 6), (6, 7), (8, 8), (10, 8), (5, 10), (8, 11), (11, 11), (3, 12), (6, 12), (10, 12), (12, 12)]
    colours = [(255, 0, 0), (255, 190, 0), (0, 90, 255), (255, 0, 190)]
    def draw(t):
        f = blank(NIGHT_SKY)
        fall(f, t)
        paint(f, tree, (0, 70, 10))
        paint(f, trunk, (90, 40, 5))
        paint(f, (Y >= 15) * 1.0, (150, 170, 215))
        for i, (x, y) in enumerate(lights):
            glow = 0.25 + 0.75 * (0.5 + 0.5 * math.sin(t * 3 + i * 2.4)) ** 2
            f[y, x] = np.array(colours[i % 4]) * glow
        shine = 0.75 + 0.25 * math.sin(t * 4)
        f[0:2, 7:9] = np.array((255, 200, 40)) * shine
        return f
    return draw

def fireworks(wx):
    rng = np.random.default_rng(11)
    colours = [(255, 60, 30), (60, 255, 80), (80, 120, 255), (255, 200, 40), (255, 60, 220), (60, 230, 255)]
    shells = [dict(start=i * 0.75, x=rng.uniform(3, 12), top=rng.uniform(3, 7), colour=colours[i % 6],
                   angles=np.linspace(0, 2 * math.pi, 14, endpoint=False) + rng.uniform(0, 1),
                   speeds=rng.uniform(4.0, 6.5, 14)) for i in range(4)]
    def draw(t):
        f = blank((0, 0, 6))
        for s in shells:
            age = (t + 0.6 - s['start']) % 3.0
            if age < 0.6:  # going up
                y = 16 - (16 - s['top']) * (1 - (1 - age / 0.6) ** 2)
                f += dots([s['x']], [y], 0.9, 2.0)[..., None] * np.array((255, 190, 110))
            elif age < 2.2:  # bang
                b = age - 0.6
                out = s['speeds'] * (1 - math.exp(-2.2 * b)) / 2.2 * 2
                xs, ys = s['x'] + np.cos(s['angles']) * out, s['top'] + np.sin(s['angles']) * out + 1.6 * b * b
                f += dots(xs, ys, 1.0, 1.0)[..., None] * np.array(s['colour']) * 1.5 * max(0, 1 - b / 1.6) ** 1.2
                f += disc(s['x'], s['top'], 1.6)[..., None] * 200 * math.exp(-b * 12)
        return f
    return draw

def pumpkin(wx):
    body = np.zeros((SIZE, SIZE))
    for x, r in ((4.2, 3.6), (7.5, 4.0), (10.8, 3.6)):
        body = np.maximum(body, np.clip(1.0 - np.hypot((X - x) / r, (Y - 9) / 5.6), 0, 0.18) / 0.18)
    ribs = 0.72 + 0.28 * np.abs(np.cos((X - 7.5) * 0.95))
    face = np.array([[c == '#' for c in row] for row in (
        "................", "................", "................", "................", "................",
        "................", "....#......#....", "...###....###...", "................", ".......##.......",
        "..#..........#..", "..###.####.###..", "...##########...", ".....##..##.....", "................",
        "................")])
    def draw(t):
        f = blank((6, 0, 14))
        paint(f, body, (0, 0, 0))
        f += (body * ribs)[..., None] * np.array((235, 80, 0))
        f[2:4, 7:9] = (20, 110, 10)
        f[1, 8:10] = (20, 110, 10)
        flicker = 0.86 + 0.09 * math.sin(t * 9) + 0.05 * math.sin(t * 23)
        f[face] = np.array((255, 215, 40)) * flicker
        return f
    return draw

def seasonal(today=None):
    """The scene for the time of year, or None."""
    d = today or date.today()
    if (d.month, d.day) in ((12, 31), (1, 1), (11, 5)):
        return 'fireworks'
    if d.month == 12:
        return 'christmas'
    if d.month == 10 and d.day >= 25:
        return 'halloween'
    return None


# --- the next 24 hours --------------------------------------------------------------------------

def graph(slots, grow=True):
    """Two LEDs for each 3 hours. Height is temperature, blue is likely rain or snow, dimmer is night."""
    temps = [s['temp'] for s in slots]
    # At least 6 degrees from bottom to top, so a steady day looks steady.
    span = max(6.0, max(temps) - min(temps))
    low = (max(temps) + min(temps) - span) / 2
    heights = [3 + (v - low) / span * 11 for v in temps]
    def draw(t):
        f = blank()
        for i, (s, h) in enumerate(zip(slots, heights)):
            if grow:
                h *= 1 - (1 - min(1, max(0, t * 1.6 - i * 0.1))) ** 3
            colour = np.array((20, 90, 255) if s['rain'] >= 0.5 else (255, 140, 0)) * (0.4 if s['night'] else 1)
            bar = np.clip(h - (SIZE - 1 - Y[:, 0]), 0, 1)[:, None, None]
            f[:, i * 2:i * 2 + 2] = bar * colour * np.array([1, 0.72])[None, :, None]  # so that bars don't merge
        return f
    return draw


# --- choosing one -------------------------------------------------------------------------------

def weather(code, night=False, wind_speed=0, wind_deg=None, moon=0.5):
    """
    The scene for an OpenWeatherMap condition code (https://openweathermap.org/weather-conditions).
    wind_speed is in m/s, wind_deg is where the wind comes from and moon is the phase from 0 to 1.
    """
    push = 0 if wind_deg is None else -math.sin(math.radians(wind_deg)) * min(wind_speed, 15) / 15
    wx = {'night': night, 'moon': moon, 'slant': push * 0.9, 'intensity': 1, 'kind': 'rain'}
    group = code // 100
    if group == 2:
        return thunder(wx)
    if group == 3:
        return rain(dict(wx, kind='drizzle', intensity=1))
    if code == 511 or 611 <= code <= 616:
        return sleet(wx)
    if group == 5:
        return rain(dict(wx, intensity={500: 0, 520: 0, 501: 1, 521: 1, 531: 1, 502: 2, 522: 2}.get(code, 3)))
    if group == 6:
        return snow(dict(wx, intensity={600: 0, 620: 0, 601: 1, 621: 1}.get(code, 2)))
    if code in (771, 781):
        return wind(wx)
    if code in (731, 751, 761, 762):
        return fog(wx, (170, 115, 50))  # sand, dust and ash
    if group == 7:
        return fog(wx)
    if code == 800:
        return clear(wx)
    if code == 801:
        return some_clouds(wx, 1)
    if code == 802:
        return some_clouds(wx, 2)
    return overcast(wx)

SEASONAL = {'christmas': christmas, 'fireworks': fireworks, 'halloween': pumpkin}

# Everything that can be tried out from the web page.
PREVIEWS = {
    'sunny': lambda: weather(800),
    'clear night': lambda: weather(800, night=True, moon=0.15),
    'few clouds': lambda: weather(801),
    'cloudy night': lambda: weather(802, night=True, moon=0.4),
    'overcast': lambda: weather(804),
    'drizzle': lambda: weather(300),
    'light rain': lambda: weather(500),
    'heavy rain and wind': lambda: weather(503, wind_speed=12, wind_deg=260),
    'thunderstorm': lambda: weather(211),
    'snow': lambda: weather(601),
    'sleet': lambda: weather(611),
    'fog': lambda: weather(741),
    'squall': lambda: weather(771),
    'christmas': lambda: christmas(None),
    'fireworks': lambda: fireworks(None),
    'halloween': lambda: pumpkin(None),
    '24 hour graph': lambda: graph([dict(temp=t, rain=r, night=n) for t, r, n in (
        (7, 0, 0), (6, 0.1, 1), (4, 0.2, 1), (3, 0.7, 1), (3, 0.9, 1), (5, 0.8, 0), (8, 0.2, 0), (9, 0, 0))]),
}
