"""Full screen list of every Connecticut river spot that is above flood stage right now.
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


def flooding(spots, got, now):
    rows, seen = [], []
    for s in spots:
        pts = got[s['gauge']]
        if not pts or now - pts[-1][0] > MAX_AGE:
            print(f"::warning::{s['name']} {s['town']} left off: no reading in 3 hours")
            continue
        t, v = pts[-1]
        seen.append(t)
        level = next((k for k in ('major', 'moderate', 'minor') if v >= s.get(k, 1e9)), None)
        if level:
            old = min(pts, key=lambda p: abs(p[0] - (t - dt.timedelta(hours=3))))[1]
            c = round(v - old, 2)
            rows.append(dict(s, v=v, t=t, level=level, trend='RISING' if c >= .1 else 'FALLING' if c <= -.1 else 'STEADY'))
    if len(seen) < len(spots) / 2:
        raise SystemExit('Too few gauges reporting; keeping the last picture')
    rank = ('major', 'moderate', 'minor').index
    rows.sort(key=lambda r: (rank(r['level']), r[r['level']] - r['v']))     # worst first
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


def picture(rows, t):
    im = Image.open(A / ('base_alert.png' if rows else 'base.png')).convert('RGB')
    # clear the river graph panel, using the plain background from the strip beside it
    bg = Image.open(A / 'list_bg.jpg').convert('RGB')
    im.paste(bg, (0, 180))
    d = ImageDraw.Draw(im)
    when = f"{t:%A} {t.hour % 12 or 12}:{t:%M %p}".upper()
    write(im, 'title', 'RIVERS FLOODING NOW' if rows else 'RIVER FLOODING', 1200, 77, NAVY)
    if not rows:
        write(im, 'list_sub', when, 1200, 141, NAVY)
        d.rectangle((X0, TOP, X1, TOP + 240), fill=NAVY)
        write(im, 'title', 'NO RIVERS ABOVE FLOOD STAGE', (X0 + X1) / 2, TOP + 120, WHITE)
        return im
    n, rivers = len(rows), len({r['name'] for r in rows})
    count = f"WORST {MOST} OF {n} SPOTS" if n > MOST else f"{n} SPOT{'S' * (n > 1)} ON {rivers} RIVER{'S' * (rivers > 1)}"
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
        d.rectangle((X0, y + (1 if i else 0), X0 + 18, y + h - 1), fill=fill)
        write(im, name if width(name, r['name']) < 560 else 'tag', r['name'], 126, m, WHITE, 'l')
        write(im, town, r['town'], 710, m, SKY, 'l')
        d.rectangle((1130, y + 8, 1470, y + h - 8), fill=fill)
        write(im, level, r['level'].upper(), 1300, m, ink)
        if r['trend'] == 'STEADY':
            write(im, trend, 'STEADY', 1650, m, WHITE)
        else:
            arrow(im, 1650, m, int(min(h - 24, 60)), r['trend'] == 'RISING', fill)
    return im


if __name__ == '__main__':
    out = Path(sys.argv[1] if len(sys.argv) > 1 else '.')
    out.mkdir(exist_ok=True)
    now = dt.datetime.now(ET)
    spots = json.loads((HERE / 'flood_spots.json').read_text())
    rows, t = flooding(spots, levels(spots, now), now)
    picture(rows, t).save(out / 'rivers-flooding-now.jpg', quality=95, subsampling=0)
    print(f'{len(rows)} flooding: ' + '; '.join(f"{r['name']} {r['town']} {r['v']} {r['level']} {r['trend']}" for r in rows))
