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
NAVY, BLUE, WHITE, GRID = '#022E67', '#1C74D0', '#FFFFFF', '#BAC7DA'
RED = '#D71B32'                          # alert look: used when any flooding is happening or forecast
# stage: (line and tag, tag lettering, pale band)
STAGE = {'minor': ('#FFD83A', NAVY, '#FFEB9C'), 'moderate': ('#F68B1F', NAVY, '#FBC48C'), 'major': (RED, WHITE, '#EB8E99')}
X0, X1, Y0, Y1 = 186, 1262, 220, 722     # chart box; everything right of x=1300 stays open for the presenter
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
    coast = r.get('kind') == 'coast'   # tides: the peak is a high tide, and enough history that the stage tags only cover past tides
    t0 = t_obs - (dt.timedelta(hours=44) if coast else PAST)
    obs = [p for p in obs if p[0] >= t0]
    fc = [p for p in points(flow.get('forecast')) if p[0] > t_obs]
    t1 = max(fc[-1][0] if fc else t_obs, t_obs + dt.timedelta(hours=24))
    peak_t, peak = max(fc, key=lambda p: p[1]) if fc else (None, None)
    high = max(v_obs, peak or v_obs)

    rising = bool(fc) and peak_t == fc[-1][0] and peak > (fc[-2][1] if len(fc) > 1 else v_obs)

    # which stages to show: minor always, and the next one up once flooding is expected
    vals = [v for _, v in obs + fc]
    need = [stages['minor']]
    for a, b in (('minor', 'moderate'), ('moderate', 'major')):
        if high >= stages.get(a, 1e9) and b in stages:
            need.append(stages[b])
    step = next(k for k in (1, 2, 5, 10, 20) if (max(vals + need) - min(vals)) / k <= 5)
    lo = math.floor(min(vals) / step) * step
    if min(vals) - lo < .15 * step and lo > 0:
        lo -= step
    # leave room above the top stage for its tag, and above the peak for its number box
    span = Y1 - Y0
    top = lambda lo: max(lo + (max(need) - lo) * span / (span - 62), lo + (max(vals) - lo) * span / (span - 150))
    hi = top(lo)
    if coast:   # leave just enough room under low tide for the current level
        lo = min(vals)
        while (min(vals) - lo) / (hi - lo) * span < 66:
            lo -= .05; hi = top(lo)
    grid = max(0, math.ceil(lo / step) * step) if coast else lo   # first number on the scale
    X = lambda t: X0 + (X1 - X0) * (t - t0).total_seconds() / (t1 - t0).total_seconds()
    Y = lambda v: Y1 - (Y1 - Y0) * (v - lo) / (hi - lo)
    shown = {k: v for k, v in stages.items() if Y(v) - 56 >= Y0}
    alert = high >= stages['minor']

    im = Image.open(A / ('base_alert.png' if alert else 'base.png')).convert('RGB')
    tx = max(1030, 640 + width('title', r['river']) / 2)   # long names stay clear of the logo
    write(im, 'title', r['river'], tx, 77, NAVY)
    write(im, 'sub', r['place'], tx, 141, NAVY)

    # chart art, drawn at 3x and scaled down so lines are smooth
    K = 3
    ox, oy, W, H = 82, 200, 1216, 540
    big = im.crop((ox, oy, ox + W, oy + H)).resize((W * K, H * K))
    g = ImageDraw.Draw(big)
    P = lambda x, y: ((x - ox) * K, (y - oy) * K)
    order = sorted(shown, key=shown.get)
    for k in order:
        g.rectangle((*P(X0, Y0), *P(X1, Y(shown[k]))), fill=STAGE[k][2])
    pts_o = [P(X(t), Y(v)) for t, v in obs]
    pts_f = [P(X(t), Y(v)) for t, v in [(t_obs, v_obs)] + fc]
    base = P(0, Y1)[1]
    if fc:   # solid water colors, so the flood bands behind never turn them muddy
        g.polygon(pts_f + [(pts_f[-1][0], base), (pts_f[0][0], base)], fill='#B9D9F7')
    g.polygon(pts_o + [(pts_o[-1][0], base), (pts_o[0][0], base)], fill='#7FB4EA')
    v = grid
    while Y(v) >= Y0:
        g.line((*P(X0, Y(v)), *P(X1, Y(v))), fill=GRID, width=2 * K); v += step
    midnight = t0.replace(hour=0, minute=0, second=0, microsecond=0)
    day = midnight + dt.timedelta(days=1)
    while day < t1:
        g.line((*P(X(day), Y0), *P(X(day), Y1)), fill=GRID, width=2 * K); day += dt.timedelta(days=1)
    for k in order:
        g.line((*P(X0, Y(shown[k])), *P(X1, Y(shown[k]))), fill=STAGE[k][0], width=6 * K)
    g.line((*P(X0, Y1), *P(X1, Y1)), fill=NAVY, width=4 * K)

    def stroke(q, w, col):
        g.line(q, fill=col, width=w * K, joint='curve')
        for x, y in (q[0], q[-1]):
            g.ellipse((x - w * K / 2, y - w * K / 2, x + w * K / 2, y + w * K / 2), fill=col)

    def dashes(q, on, off, w, col):
        on, off = on * K, off * K
        cut, pos, drawing = [q[0]], 0, True
        for (ax, ay), (bx, by) in zip(q, q[1:]):
            L = math.hypot(bx - ax, by - ay); s = 0
            while L and pos + (L - s) >= (on if drawing else off):
                s += (on if drawing else off) - pos
                c = (ax + (bx - ax) * s / L, ay + (by - ay) * s / L)
                if drawing:
                    stroke(cut + [c], w, col)
                cut, pos, drawing = [c], 0, not drawing
            pos += L - s; cut.append((bx, by))
        if drawing and len(cut) > 1:
            stroke(cut, w, col)

    if fc:
        stroke(pts_f, 18, WHITE)   # white edge keeps the dashes clear on any color
        dashes(pts_f, 20, 19, 10, BLUE)
    stroke(pts_o, 12, NAVY)
    marks = [(t_obs, v_obs, NAVY, f'NOW {v_obs:.1f} FT', f"AT {clock(t_obs)[:-4]}")]
    if fc:
        # forecast box and dot take the flood stage color; blue when no flooding is expected
        stage = next((k for k in ('major', 'moderate', 'minor') if peak >= stages.get(k, 1e9)), None)
        marks.append((peak_t, peak, STAGE[stage][0] if stage else BLUE, f'{peak:.1f} FT', ('STILL RISING ' if rising else 'HIGH TIDE ' if coast else 'CREST ') + clock(peak_t)))
    for t, v, c, *_ in marks:
        x, y = P(X(t), Y(v))
        for rad, col in ((21, WHITE), (16, c)):
            g.ellipse((x - rad * K, y - rad * K, x + rad * K, y + rad * K), fill=col)
    im.paste(big.resize((W, H), Image.LANCZOS), (ox, oy))
    d = ImageDraw.Draw(im)

    v = grid
    while Y(v) >= Y0 + 16:
        write(im, 'axis', ft(v), X0 - 18, Y(v), NAVY, 'r'); v += step
    # day names, only where the day has room
    day = midnight
    while day < t1:
        a, b = max(X0, X(day)), min(X1, X(day + dt.timedelta(days=1)))
        s = f'{day:%a}'.upper()
        if width('day', s) + 10 < b - a:
            write(im, 'day', s, (a + b) / 2, Y1 + 42, NAVY)
        day += dt.timedelta(days=1)

    # stage tags: one tidy column at the left, same width; when lines are close the lower tag slides down
    taken, tags = [], []
    def draw_tag(box, s, k):
        d.rectangle(box, fill=STAGE[k][0])
        write(im, 'tag', s, (box[0] + box[2]) / 2, (box[1] + box[3]) / 2, STAGE[k][1])
    hits = lambda b, o: b[0] < o[2] and b[2] > o[0] and b[1] < o[3] and b[3] > o[1]
    names = {k: f'{k.upper()} {ft(shown[k])} FT' for k in order}
    w, floor = max(width('tag', n) for n in names.values()) + 28, 0
    th = 46 if coast else 54
    for k in reversed(order):
        s, y = names[k], max(Y(shown[k]) + 3 - th, floor)
        box = (X0, y, X0 + w, y + th); floor = y + th + 3
        draw_tag(box, s, k)
        tags.append((box, s, k))
        taken.append(box)

    # number boxes: the spot that covers the least of the line, tags and dots
    line = [(x / K + ox, y / K + oy) for x, y in pts_o + pts_f]
    line = [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for a, b in zip(line, line[1:])
            for n in [max(1, round(math.dist(a, b) / 6))] for i in range(n)]
    if coast:   # current tide: a small tag on the bottom edge, straight below its dot
        s = f'{v_obs:.1f} FT AT {clock(t_obs)[:-4]}'
        w, x = width('tag', s) + 28, X(t_obs)
        d.line((x, Y(v_obs) + 20, x, Y1 - 52), fill=NAVY, width=5)
        b = (x - 2, Y1 - 52, x + w, Y1)
        d.rectangle(b, fill=NAVY)
        write(im, 'tag', s, x + w / 2, Y1 - 26, WHITE)
        taken.append(b)
    for t, v, c, s1, s2 in reversed(marks[1:] if coast else marks):
        w = max(width('num', s1), width('when', s2)) + 36; h = 112
        cx, cy = X(t), Y(v)
        best = None
        for x in range(X0 + 8, int(X1 - w) + 25, 12):
            for y in range(Y0 - 4, Y1 - h - 6, 12):
                b = (x, y, x + w, y + h)
                gap = math.hypot(max(b[0] - cx, 0, cx - b[2]), max(b[1] - cy, 0, cy - b[3]))
                if gap < 24:
                    continue
                cost = gap + .12 * abs(x + w / 2 - cx) + (12 if y > cy else 0)
                cost += 5000 * sum(hits(b, o) for o in taken)
                cost += 5000 * any(hits(b, (X(m[0]) - 24, Y(m[1]) - 24, X(m[0]) + 24, Y(m[1]) + 24)) for m in marks)
                cost += 40 * sum(b[0] - 10 < px < b[2] + 10 and b[1] - 10 < py < b[3] + 10 for px, py in line)
                if best is None or cost < best[0]:
                    best = (cost, b, gap)
        b = best[1]
        if best[2] > 60:   # far from its dot: join them with a line
            ex, ey = min(max(cx, b[0]), b[2]), min(max(cy, b[1]), b[3])
            k = 20 / best[2]
            d.line((cx + (ex - cx) * k, cy + (ey - cy) * k, ex, ey), fill=c, width=5)
            for tag in tags:   # keep the stage names readable
                draw_tag(*tag)
        d.rectangle(b, fill=c, outline=WHITE, width=4)
        ink = next((i for f, i, _ in STAGE.values() if f == c), WHITE)
        write(im, 'num', s1, (b[0] + b[2]) / 2, b[1] + 41, ink)
        write(im, 'when', s2, (b[0] + b[2]) / 2, b[1] + 88, ink)
        taken.append(b)

    # one headline under the chart
    cat = lambda v: next((k.upper() for k in ('major', 'moderate', 'minor') if v >= stages.get(k, 1e9)), None)
    now_c, fc_c = cat(v_obs), cat(peak) if fc else None
    rank = [None, 'MINOR', 'MODERATE', 'MAJOR'].index
    if rank(fc_c) > rank(now_c):
        head = f'{fc_c} FLOODING FORECAST'
    elif now_c:
        head = f'{now_c} FLOODING NOW'
    else:
        head = f'NO FLOODING THROUGH {clock(fc[-1][0])}' if fc else 'NO FLOODING NOW'
    # the headline box matches the flood stage it names: yellow minor, orange moderate, red major
    level = max(now_c, fc_c, key=rank)
    fill, ink = STAGE[level.lower()][:2] if level else (NAVY, WHITE)
    d.rectangle((82, 804, 1299, 919), fill=fill, outline=WHITE, width=5)
    write(im, 'head', head, 690, 862, ink)
    return im, f"{r['file']}: {v_obs:.1f} ft at {clock(t_obs)}, high {peak}, {head}"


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
