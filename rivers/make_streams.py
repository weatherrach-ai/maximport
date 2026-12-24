"""One 1920x1080 board of smaller rivers: the level now (USGS) and how close it is to flooding.
These gauges have official flood stages but no forecast. Stages and towns are in streams.json."""
import json, sys, urllib.request, datetime as dt
from pathlib import Path
from PIL import Image, ImageDraw
from make_rivers import A, ET, HERE, NAVY, SKY, STAGE, WHITE, clock, ft, write

USGS = 'https://waterservices.usgs.gov/nwis/iv/?format=json&parameterCd=00065&period=PT8H&sites='
MAX_AGE = dt.timedelta(hours=3)
PANEL, LINE, TRACK = '#022E67', '#2C5A94', '#0F4488'
TOP, ROW = 256, 73
BAR0, FLOOD, BAR1 = 760, 1160, 1340      # bar: empty, flood stage, top of the scale


def readings(sites):
    with urllib.request.urlopen(USGS + ','.join(sites), timeout=60) as r:
        series = json.load(r)['value']['timeSeries']
    out = {}
    for s in series:
        pts = sorted((dt.datetime.fromisoformat(x['dateTime']).astimezone(ET), float(x['value']))
                     for b in s['values'] for x in b['value'] if float(x['value']) > -900)
        if pts:
            out[s['sourceInfo']['siteCode'][0]['value']] = pts
    return out


def trend(pts):
    t, v = pts[-1]
    old = min(pts, key=lambda p: abs(p[0] - (t - dt.timedelta(hours=3))))[1]
    c = v - old
    return 'RISING FAST' if c >= 1 else 'RISING' if c >= .2 else 'FALLING' if c <= -.2 else 'STEADY'


def board(streams, data, now):
    rows = []
    for s in streams:
        pts = data.get(s['site'])
        if pts and now - pts[-1][0] <= MAX_AGE:
            v = pts[-1][1]
            level = next((k for k in ('major', 'moderate', 'minor') if v >= s.get(k, 1e9)), None)
            rows.append(dict(s, v=v, t=pts[-1][0], trend=trend(pts), level=level, left=round(s['minor'] - v, 1)))
    if not rows:
        raise ValueError('no recent stream readings')
    rows.sort(key=lambda r: r['v'] / r['minor'], reverse=True)      # closest to flooding first
    im = Image.open(A / ('base_alert.png' if any(r['level'] for r in rows) else 'base.png')).convert('RGB')
    write(im, 'title', 'SMALLER RIVERS', 1040, 77, NAVY)
    write(im, 'sub', 'HOW CLOSE TO FLOODING', 1040, 141, NAVY)
    d = ImageDraw.Draw(im)
    d.rectangle((82, 196, 1825, TOP + ROW * len(rows)), fill=PANEL)
    write(im, 'small', f"AS OF {clock(min(r['t'] for r in rows))}", 104, 226, SKY, 'l')
    write(im, 'small', 'LEVEL NOW', 662, 226, SKY)
    write(im, 'small', 'FLOOD STAGE', FLOOD, 226, SKY)
    for i, r in enumerate(rows):
        y = TOP + i * ROW
        m = y + ROW / 2
        d.rectangle((82, y, 1825, y + 2), fill=LINE)
        write(im, 'feet', r['name'], 104, m - 14, WHITE, 'l')
        write(im, 'small', r['town'], 104, m + 20, SKY, 'l')
        write(im, 'tag', f"{r['v']:.1f} FT", 662, m, WHITE)
        # bar: fills toward flood stage, then through one block per flood stage
        d.rectangle((BAR0, m - 17, FLOOD, m + 17), fill=TRACK)
        steps = [k for k in ('minor', 'moderate', 'major') if k in r]
        w = (BAR1 - FLOOD) / 3
        for j, k in enumerate(steps):
            d.rectangle((FLOOD + j * w, m - 17, FLOOD + (j + 1) * w, m + 17), fill=STAGE[k][0])
        knots = [(0, BAR0)] + [(r[k], FLOOD + j * w) for j, k in enumerate(steps)]
        knots.append((r[steps[-1]] * 1.15, FLOOD + len(steps) * w))
        x = knots[-1][1]
        for (a, xa), (b, xb) in zip(knots, knots[1:]):
            if r['v'] <= b:
                x = xa + (xb - xa) * max(0, r['v'] - a) / (b - a)
                break
        d.rectangle((BAR0, m - 9, x, m + 9), fill=WHITE)
        d.ellipse((x - 14, m - 14, x + 14, m + 14), fill=WHITE, outline=NAVY, width=3)
        d.rectangle((FLOOD - 3, m - 25, FLOOD + 2, m + 25), fill=WHITE)
        if r['level']:
            d.rectangle((1368, y + 5, 1812, y + ROW - 3), fill=STAGE[r['level']][0])
        ink = STAGE[r['level']][1] if r['level'] else WHITE
        top = f"{r['level']} FLOODING".upper() if r['level'] else f"{r['left']:.1f} FT TO FLOOD STAGE"
        write(im, 'chip', top, 1590, m - 13, ink)
        write(im, 'small', r['trend'], 1590, m + 20, ink if r['level'] else SKY)
    return im, '; '.join(f"{r['name']} {r['v']} {r['trend']} {r['level'] or ''}".strip() for r in rows)


if __name__ == '__main__':
    out = Path(sys.argv[1] if len(sys.argv) > 1 else '.'); out.mkdir(exist_ok=True)
    streams = json.loads((HERE / 'streams.json').read_text())
    im, note = board(streams, readings([s['site'] for s in streams]), dt.datetime.now(ET))
    im.save(out / 'smaller-rivers.jpg', quality=95, subsampling=0)
    print(note)
