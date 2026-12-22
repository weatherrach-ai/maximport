"""Builds one 1920x1080 river level graph per gauge in rivers.json, for FOX61 Weather Impact.
River levels, forecasts and flood stages all come from NOAA (api.water.noaa.gov)."""
import json, math, sys, time, urllib.request, datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw

HERE = Path(__file__).parent
A = HERE / 'assets'
ET = ZoneInfo('America/New_York')
API = 'https://api.water.noaa.gov/nwps/v1/gauges/'
PAST = dt.timedelta(hours=36)            # how much observed history to show
OBS_MAX_AGE = dt.timedelta(hours=6)      # older readings: keep the last picture
NAVY, BLUE, LIGHT, PALE, GRAY, WHITE = '#022E67', '#285DA3', '#59C8FF', '#E8EEF6', '#A3B1CB', '#FFFFFF'
RED = '#D71B32'                          # alert look: used when any flooding is happening or forecast
X0, X1, Y0, Y1 = 180, 1512, 285, 705     # chart box
LET = json.loads((A / 'letters.json').read_text())
SHEET = {k: Image.open(A / f'{k}.png').convert('L') for k in LET['styles']}


def get(path):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(API + path, timeout=40) as r:
                return json.load(r)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(6)


def width(style, s):
    m = LET['styles'][style]
    return sum(m['adv'][c] for c in s) + sum(m['kern'].get(a + b, 0) for a, b in zip(s, s[1:]))


def write(im, style, s, x, y, color, align='c'):
    """y is the vertical middle of the capital letters."""
    m = LET['styles'][style]
    w = width(style, s)
    x -= {'c': w / 2, 'l': 0, 'r': w}[align]
    sheet = SHEET[style]
    for i, c in enumerate(s):
        k = LET['chars'].index(c)
        g = sheet.crop((k * m['cell'], 0, (k + 1) * m['cell'], sheet.height))
        im.paste(Image.new('RGB', g.size, color), (round(x) - m['pad'], round(y - sheet.height / 2)), g)
        x += m['adv'][c] + m['kern'].get(s[i:i + 2], 0)
    return w


def points(block):
    if (block or {}).get('primaryUnits') not in (None, 'ft', ''):
        raise ValueError(f"unexpected units {block['primaryUnits']}")
    return sorted((dt.datetime.fromisoformat(p['validTime'].replace('Z', '+00:00')).astimezone(ET), p['primary'])
                  for p in (block or {}).get('data') or [] if p['primary'] is not None and p['primary'] > -900)


def clock(t):
    return f"{t.hour % 12 or 12}{f':{t:%M}' if t.minute else ''} {t:%p} {t:%a}".upper()


def ft(v):
    return f'{v:.1f}'.removesuffix('.0')


def graphic(r, info, flow, now):
    stages = {k: (info['flood']['categories'].get(k) or {}).get('stage') for k in ('minor', 'moderate', 'major')}
    stages = {k: v for k, v in stages.items() if v is not None and v > -900}
    if 'minor' not in stages:
        raise ValueError('no flood stage')
    obs = points(flow.get('observed'))
    if not obs or now - obs[-1][0] > OBS_MAX_AGE:
        raise ValueError(f'no recent reading (last: {obs[-1][0] if obs else None})')
    t_obs, v_obs = obs[-1]
    t0 = t_obs - PAST
    obs = [p for p in obs if p[0] >= t0]
    fc = [p for p in points(flow.get('forecast')) if p[0] > t_obs]
    t1 = max(fc[-1][0] if fc else t_obs, t_obs + dt.timedelta(hours=24))
    peak_t, peak = max(fc, key=lambda p: p[1]) if fc else (None, None)
    high = max(v_obs, peak or v_obs)

    # vertical scale: always shows flood stage, and the next stage up once flooding is expected
    vals = [v for _, v in obs + fc]
    top = max(vals + [stages['minor']])
    for lo, hi in (('minor', 'moderate'), ('moderate', 'major')):
        if high >= stages.get(lo, 1e9) and hi in stages:
            top = max(top, stages[hi])
    lo = min(vals)
    step = next(s for s in (1, 2, 5, 10) if (top - lo) / s <= 6)
    lo = math.floor(lo / step) * step
    if min(vals) - lo < .1 * step and lo > 0:
        lo -= step
    hi = top + (top - lo) * .09
    X = lambda t: X0 + (X1 - X0) * (t - t0).total_seconds() / (t1 - t0).total_seconds()
    Y = lambda v: Y1 - (Y1 - Y0) * (v - lo) / (hi - lo)

    alert = high >= stages['minor']
    zone, line = ('#FBDDE1', RED) if alert else ('#D3EFFF', LIGHT)
    im = Image.open(A / ('base_alert.png' if alert else 'base.png')).convert('RGB')
    write(im, 'title', r['river'], 1213, 79, NAVY)
    write(im, 'sub', r['place'], 1213, 140, BLUE)
    d = ImageDraw.Draw(im)
    # day header
    d.rectangle((82, 196, 1825, 255), fill=NAVY)
    day = t0.replace(hour=0, minute=0, second=0, microsecond=0)
    n = 0
    while day < t1:
        nxt = (day + dt.timedelta(days=1)).replace(hour=0)
        a, b = max(X0, X(day)), min(X1, X(nxt))
        d.rectangle((a, 196, b, 255), fill=NAVY if n % 2 else BLUE)
        for s in (f'{day:%A} {day.month}/{day.day}'.upper(), f'{day:%a} {day.month}/{day.day}'.upper(), f'{day:%a}'.upper()):
            if width('day', s) < b - a - 16:
                write(im, 'day', s, (a + b) / 2, 226, WHITE)
                break
        noon = day.replace(hour=12)
        if t0 <= noon <= t1 and X0 + 45 < X(noon) < X1 - 45:
            d.line((X(noon), Y1, X(noon), Y1 + 10), fill=GRAY, width=3)
            write(im, 'axis', 'NOON', X(noon), Y1 + 32, BLUE)
        day = nxt; n += 1

    # chart art, drawn at 3x and scaled down so lines are smooth
    K = 3
    ox, oy, W, H = 82, 256, 1744, 460
    big = im.crop((ox, oy, ox + W, oy + H)).resize((W * K, H * K))
    g = ImageDraw.Draw(big)
    P = lambda x, y: ((x - ox) * K, (y - oy) * K)
    g.rectangle((*P(X0, Y0 - 29), *P(X1, Y(stages['minor']))), fill=zone)     # flood zone
    v = lo
    while v <= hi:
        g.line((*P(X0, Y(v)), *P(X1, Y(v))), fill='#D0D9E6', width=2 * K); v += step
    day = t0.replace(hour=0, minute=0, second=0, microsecond=0) + dt.timedelta(days=1)
    while day < t1:
        g.line((*P(X(day), Y0 - 29), *P(X(day), Y1)), fill=GRAY, width=2 * K); day += dt.timedelta(days=1)
    shown = {k: s for k, s in stages.items() if s <= hi}
    for s in shown.values():
        g.line((*P(X0, Y(s)), *P(X1, Y(s))), fill=line, width=5 * K)
    g.line((*P(X0, Y1), *P(X1, Y1)), fill=NAVY, width=3 * K)

    def path(pts, col, w):
        q = [P(X(t), Y(v)) for t, v in pts]
        g.line(q, fill=col, width=w * K, joint='curve')
        for x, y in (q[0], q[-1]):
            g.ellipse((x - w * K / 2, y - w * K / 2, x + w * K / 2, y + w * K / 2), fill=col)

    def dots(pts, col, radius, gap):
        q = [(X(t), Y(v)) for t, v in pts]; left = gap
        for (ax, ay), (bx, by) in zip(q, q[1:]):
            L = math.hypot(bx - ax, by - ay); s = left
            while s <= L:
                x, y = P(ax + (bx - ax) * s / L, ay + (by - ay) * s / L)
                g.ellipse((x - radius * K, y - radius * K, x + radius * K, y + radius * K), fill=col); s += gap
            left = s - L

    path(obs, NAVY, 9)
    if fc:
        dots([(t_obs, v_obs)] + fc, BLUE, 5.5, 19)
    marks = [(t_obs, v_obs, NAVY)] + ([(peak_t, peak, BLUE)] if fc else [])
    for t, v, c in marks:
        x, y = P(X(t), Y(v))
        for rad, col in ((17, WHITE), (13, c)):
            g.ellipse((x - rad * K, y - rad * K, x + rad * K, y + rad * K), fill=col)
    im.paste(big.resize((W, H), Image.LANCZOS), (ox, oy))
    d = ImageDraw.Draw(im)

    v = lo
    while v <= hi:
        write(im, 'axis', ft(v), X0 - 18, Y(v), NAVY, 'r'); v += step
    # stage tags at right, pushed apart when close together
    tags = sorted(((Y(s), k, s) for k, s in shown.items()), reverse=True)
    ys = [t[0] for t in tags]
    for i in range(1, len(ys)):
        ys[i] = min(ys[i], ys[i - 1] - 50)
    ys[-1] = max(ys[-1], 284)            # stay below the day header
    for i in range(len(ys) - 2, -1, -1):
        ys[i] = max(ys[i], ys[i + 1] + 50)
    for y, (_, k, s) in zip(ys, tags):
        d.rectangle((X1 + 24, y - 22, 1812, y + 22), fill=({'minor': '#F4A3AD', 'moderate': RED, 'major': '#8E0F20'} if alert else
                                                   {'minor': LIGHT, 'moderate': BLUE, 'major': NAVY})[k])
        write(im, 'tag', f'{k.upper()} {ft(s)} FT', (X1 + 24 + 1812) / 2, y, NAVY if k == 'minor' else WHITE)
    # number labels on the two dots
    for i, (t, v, c) in enumerate(marks):
        s = f'{v:.1f} FT'; w = width('day', s)
        x = min(max(X(t), X0 + w / 2 + 14), X1 - w / 2 - 12)
        y = Y(v) - 42
        if y < Y0 - 5: y = Y(v) + 42
        d.rectangle((x - w / 2 - 10, y - 20, x + w / 2 + 10, y + 20), fill=c)
        write(im, 'day', s, x, y, WHITE)

    # bottom strip
    cat = lambda v: next((k.upper() for k in ('major', 'moderate', 'minor') if v >= stages.get(k, 1e9)), None)
    now_c, fc_c = cat(v_obs), cat(peak) if fc else None
    order = [None, 'MINOR', 'MODERATE', 'MAJOR']
    if order.index(fc_c) > order.index(now_c):
        head, big_t = 'FORECAST', f'{fc_c} FLOODING'
    elif now_c:
        head, big_t = 'HAPPENING NOW', f'{now_c} FLOODING'
    else:
        head, big_t = ('FORECAST' if fc else 'RIGHT NOW'), 'NO FLOODING'
    # NWS forecasts stop after 2 to 3 days, so say so when the river is still going up at the end
    rising = fc and peak_t == fc[-1][0] and peak > (fc[-2][1] if len(fc) > 1 else v_obs)
    last = f"THROUGH {clock(fc[-1][0])}" if fc and big_t == 'NO FLOODING' else f"FLOOD STAGE {ft(stages['minor'])} FT"
    cells = [(300, 'LATEST LEVEL', f'{v_obs:.1f} FT', clock(t_obs))]
    cells.append((775, 'FORECAST HIGH', f'{peak:.1f} FT', ('STILL RISING ' if rising else '') + clock(peak_t)) if fc else (775, 'FORECAST', 'NONE', 'NOT ISSUED BY NWS'))
    cells.append((1400, head, big_t, last))
    if alert:   # red box behind the flooding words
        d.rectangle((1020, 781, 1812, 909), fill=RED)
    for x, a, b, c in cells:
        write(im, 'small', a, x, 796, WHITE if alert and x == 1400 else LIGHT)
        write(im, 'big', b, x, 844, WHITE)
        write(im, 'small', c, x, 890, WHITE)
    for x in ((530,) if alert else (530, 1020)):
        d.rectangle((x, 790, x + 2, 901), fill=BLUE)
    return im, f"{r['file']}: {v_obs:.1f} ft at {clock(t_obs)}, high {peak}, {big_t}"


if __name__ == '__main__':
    out = Path(sys.argv[1] if len(sys.argv) > 1 else '.'); out.mkdir(exist_ok=True)
    now = dt.datetime.now(ET)
    good = 0
    for r in json.loads((HERE / 'rivers.json').read_text()):
        try:   # one gauge being down never stops the others; its last picture stays up
            im, note = graphic(r, get(r['gauge']), get(r['gauge'] + '/stageflow'), now)
            im.save(out / f"{r['file']}.jpg", quality=95, subsampling=0)
            print(note); good += 1
        except Exception as e:
            print(f"::warning::{r['file']} not updated: {e}")
    if not good:
        sys.exit('No river could be updated; keeping the last pictures')
