"""Full screen list of every Connecticut river spot that is above flood stage right now.
Below them: spots forecast to start flooding within 12 hours, marked MINOR SOON.
Levels come from USGS, or from NOAA when USGS has none. Spots and flood stages are in flood_spots.json."""
import json, sys, datetime as dt
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image, ImageDraw
from make_rivers import A, ET, HERE, NAVY, SKY, STAGE, WHITE, get, points, width, write
from make_streams import readings

MAX_AGE = dt.timedelta(hours=3)      # older readings are left off
FRESH = dt.timedelta(minutes=90)     # USGS older than this: also ask NOAA
X0, X1, TOP, BOTTOM = 82, 1825, 196, 920
SOON = dt.timedelta(hours=12)        # not flooding yet: listed when forecast to start within this
LEVELS = ('minor', 'moderate', 'major')
MOST = 14                            # rows that still read well on TV


def levels(spots, now):
    try:
        data = readings([s['site'] for s in spots if 'site' in s])
    except Exception as e:
        print(f'::warning::USGS not reached, using NOAA: {e}')
        data = {}
    got = {s['gauge']: data.get(s.get('site')) or [] for s in spots}

    def noaa(s):
        try:
            return s['gauge'], points(get(s['gauge'] + '/stageflow').get('observed'))[-200:]
        except Exception as e:
            print(f"::warning::{s['gauge']} not reached at NOAA: {e}")
            return s['gauge'], []
    late = [s for s in spots if not got[s['gauge']] or now - got[s['gauge']][-1][0] > FRESH]
    with ThreadPoolExecutor(5) as pool:
        for g, pts in pool.map(noaa, late):
            if pts and (not got[g] or pts[-1][0] > got[g][-1][0]):
                got[g] = pts
    return got


def forecasts(spots, now):
    def one(s):
        try:
            pts = points(get(s['gauge'] + '/stageflow').get('forecast'))
            return s['gauge'], [p for p in pts if p[0] > now]
        except Exception as e:
            print(f"::warning::{s['gauge']} forecast not reached: {e}")
            return s['gauge'], []
    with ThreadPoolExecutor(5) as pool:
        return dict(pool.map(one, spots))


def ahead(s, level, pts):
    """Highest flood level the forecast reaches above the current one, and when it first gets there."""
    now = LEVELS.index(level) if level else -1
    for k in reversed(LEVELS[now + 1:]):
        t = next((t for t, v in pts if v >= s.get(k, 1e9)), None)
        if t:
            return k, t
    return None


def day(t, now):
    if t.date() == now.date():
        return 'TONIGHT' if t.hour >= 18 else 'TODAY'
    return f'{t:%A}'.upper()


def flooding(spots, got, now, fcst=None):
    fcst = fcst or {}

    rows, seen = [], []
    for s in spots:
        pts = got[s['gauge']]
        if not pts or now - pts[-1][0] > MAX_AGE:
            print(f"::warning::{s['name']} {s['town']} left off: no reading in 3 hours")
            continue
        t, v = pts[-1]
        seen.append(t)
        level = next((k for k in ('major', 'moderate', 'minor') if v >= s.get(k, 1e9)), None)
        pts_ahead = fcst.get(s['gauge']) or []
        start = None if level else next((a for a, b in pts_ahead if b >= s.get('minor', 1e9)), None)
        soon = bool(start and start - now <= SOON)
        if level or soon:
            old = min(pts, key=lambda p: abs(p[0] - (t - dt.timedelta(hours=3))))[1]
            c = round(v - old, 2)
            up = ahead(s, level or 'minor', pts_ahead)
            rows.append(dict(s, v=v, t=t, level=level or 'minor', soon=soon, up=up and (up[0], day(up[1], now)), trend='RISING' if c >= .1 else 'FALLING' if c <= -.1 else 'STEADY'))
    if len(seen) < len(spots) / 2:
        raise SystemExit('Too few gauges reporting; keeping the last picture')
    rank = ('major', 'moderate', 'minor').index
    rows.sort(key=lambda r: (r['soon'], rank(r['level']), r[r['level']] - r['v']))     # worst first
    return rows, min(r['t'] for r in rows) if rows else min(seen)


def arrow(im, x, y, size, up, color):
    k, pad = 4, 8
    w = size + 2 * pad
    pic = Image.new('RGB', (w * k, w * k), NAVY)
    g = ImageDraw.Draw(pic)
    shape = [(.5, 0), (1, .52), (.7, .52), (.7, 1), (.3, 1), (.3, .52), (0, .52)]
    pts = [((pad + a * size) * k, (pad + (b if up else 1 - b) * size) * k) for a, b in shape]
    g.line(pts + pts[:2], fill=WHITE, width=9 * k, joint='curve')
    g.polygon(pts, fill=color)
    im.paste(pic.resize((w, w), Image.LANCZOS), (round(x - w / 2), round(y - w / 2)))


def outlook(im, y, h, up, when, big):
    """Filled box in the color of the level a river is forecast to reach, with the day."""
    fill, ink = STAGE[up]
    d = ImageDraw.Draw(im)
    d.rectangle((1482, y + 8, 1817, y + h - 8), fill=fill)
    w = int(min(h - 40, 60)) if big else int(h - 26)
    k = 4
    mask = Image.new('L', (w * k, w * k))
    shape = [(.5, 0), (1, .52), (.7, .52), (.7, 1), (.3, 1), (.3, .52), (0, .52)]
    ImageDraw.Draw(mask).polygon([(a * w * k, b * w * k) for a, b in shape], fill=255)
    im.paste(Image.new('RGB', (w, w), ink), (1498, round(y + (h - w) / 2)), mask.resize((w, w), Image.LANCZOS))
    if big:
        style = 'list_sub' if h >= 88 else 'small'
        gap = 19.5 if h >= 88 else 14
        write(im, style, up.upper(), 1690, y + h / 2 - gap, ink)
        write(im, style, when, 1690, y + h / 2 + gap, ink)
    else:
        write(im, 'small', f'{up.upper()} {when[:3] if when.endswith("DAY") and when != "TODAY" else when}', (1498 + w + 1817) / 2, y + h / 2, ink)


def picture(rows, t):
    im = Image.open(A / ('base_alert.png' if rows else 'base.png')).convert('RGB')
    # clear the river graph panel, using the plain background from the strip beside it
    bg = Image.open(A / 'list_bg.jpg').convert('RGB')
    im.paste(bg, (0, 180))
    d = ImageDraw.Draw(im)
    when = f"{t:%A} {t.hour % 12 or 12}:{t:%M %p}".upper()
    active = [r for r in rows if not r.get('soon')]
    write(im, 'title', 'RIVERS FLOODING NOW' if active else 'RIVER FLOODING', 1200, 77, NAVY)
    if not rows:
        write(im, 'list_sub', when, 1200, 141, NAVY)
        d.rectangle((X0, TOP, X1, TOP + 240), fill=NAVY)
        write(im, 'title', 'NO RIVERS ABOVE FLOOD STAGE', (X0 + X1) / 2, TOP + 120, WHITE)
        return im
    n, rivers = len(active), len({r['name'] for r in active})
    count = f"WORST {MOST} OF {n} SPOTS" if n > MOST else f"{n} SPOT{'S' * (n > 1)} ON {rivers} RIVER{'S' * (rivers > 1)}"
    if not n:
        count = 'NONE FLOODING YET'
    write(im, 'list_sub', f'{count} • {when}', 1200, 141, NAVY)
    rows = rows[:MOST]
    h = min(100, (BOTTOM - TOP) / len(rows))
    big = h >= 68
    name, town, level, trend = ('list_name', 'list_town', 'list_level', 'list_trend') if big else ('tag', 'when', 'tag', 'feet')
    d.rectangle((X0, TOP, X1, TOP + h * len(rows)), fill=NAVY)
    for i, r in enumerate(rows):
        y = TOP + i * h
        m = y + h / 2
        fill, ink = STAGE[r['level']]
        if i:
            d.rectangle((X0, y - 1, X1, y + 1), fill='#5F86BD')
        if not r.get('soon'):
            d.rectangle((X0, y + (1 if i else 0), X0 + 18, y + h - 1), fill=fill)
        write(im, name if width(name, r['name']) < 560 else 'tag', r['name'], 126, m, WHITE, 'l')
        write(im, town, r['town'], 710, m, SKY, 'l')
        if r.get('soon'):
            d.rectangle((1130, y + 8, 1470, y + h - 8), outline=fill, width=6 if big else 3)
            write(im, level if big else 'small', 'MINOR SOON', 1300, m, WHITE)
        else:
            d.rectangle((1130, y + 8, 1470, y + h - 8), fill=fill)
            write(im, level, r['level'].upper(), 1300, m, ink)
        if r.get('up'):
            outlook(im, y, h, *r['up'], big)
        elif r['trend'] == 'STEADY':
            write(im, trend, 'STEADY', 1650, m, WHITE)
        else:
            arrow(im, 1650, m, int(min(h - 24, 60)), r['trend'] == 'RISING', fill)
    return im


if __name__ == '__main__':
    out = Path(sys.argv[1] if len(sys.argv) > 1 else '.')
    out.mkdir(exist_ok=True)
    now = dt.datetime.now(ET)
    spots = json.loads((HERE / 'flood_spots.json').read_text())
    rows, t = flooding(spots, levels(spots, now), now, forecasts(spots, now))
    picture(rows, t).save(out / 'rivers-flooding-now.jpg', quality=95, subsampling=0)
    # the same list as text, for the article page (hub/site/rivers-now.html)
    (out / 'rivers-flooding-now.json').write_text(json.dumps({'made': now.isoformat(timespec='seconds'), 'oldest_reading': t.isoformat(), 'rows': [
        {'name': r['name'], 'town': r['town'], 'level': r['level'], 'soon': r['soon'], 'trend': r['trend'],
         'up': r['up'] and list(r['up'])} for r in rows]}))
    print(f"{sum(not r['soon'] for r in rows)} flooding: " + '; '.join(f"{r['name']} {r['town']} {r['v']} {'SOON ' * r['soon']}{r['level']} {r['trend']} {r['up'] or ''}" for r in rows))
