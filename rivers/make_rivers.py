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
PAST = dt.timedelta(hours=30)            # how much observed history to show
OBS_MAX_AGE = dt.timedelta(hours=6)      # older readings: keep the last picture
NAVY, SKY, WHITE = '#022E67', '#59C8FF', '#FFFFFF'
# flood stage colors match NOAA's flood maps: (band, lettering)
STAGE = {'minor': ('#F8962A', NAVY), 'moderate': ('#DE3535', WHITE), 'major': ('#A33AD1', WHITE)}
FULL_SCREEN = False    # True: the chart fills the screen. False: everything right of x=1300 stays open for the presenter
X0, X1, Y0, Y1, BAND = 356, 1826 if FULL_SCREEN else 1300, 196, 716, 108   # chart
TIDES = 'https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?date=today&product=water_level&datum=MLLW&time_zone=gmt&units=english&format=json&application=fox61&station='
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


def smooth(pts, n=12):
    """A smooth curve through the points that never goes above or below them."""
    x, y = [t.timestamp() for t, _ in pts], [v for _, v in pts]
    h = [b - a for a, b in zip(x, x[1:])]
    s = [(b - a) / k for a, b, k in zip(y, y[1:], h)]
    m = [s[0]] + [0 if a * b <= 0 else 2 * a * b / (a + b) for a, b in zip(s, s[1:])] + [s[-1]]
    out = []
    for i in range(len(h)):
        for j in range(n):
            t = j / n
            out.append((x[i] + t * h[i], (1 + 2 * t) * (1 - t) ** 2 * y[i] + t * (1 - t) ** 2 * h[i] * m[i]
                        + t * t * (3 - 2 * t) * y[i + 1] + t * t * (t - 1) * h[i] * m[i + 1]))
    return out + [(x[-1], y[-1])]


def newest_tides(station, after):
    """Latest readings straight from the NOAA tide gauge; if it is down, the regular feed is used alone."""
    try:
        with urllib.request.urlopen(TIDES + station, timeout=30) as r:
            rows = json.load(r)['data']
        got = [(dt.datetime.strptime(x['t'], '%Y-%m-%d %H:%M').replace(tzinfo=dt.timezone.utc).astimezone(ET), float(x['v']))
               for x in rows if x['v']]
        return [p for p in got if p[0] > after]
    except Exception as e:
        print(f'tide gauge {station} not used: {e}')
        return []


def graphic(r, info, flow, now):
    stages = {k: (info['flood']['categories'].get(k) or {}).get('stage') for k in ('minor', 'moderate', 'major')}
    stages = {k: v for k, v in stages.items() if v is not None and v > -900}
    if 'minor' not in stages:
        raise ValueError('no flood stage')
    obs = points(flow.get('observed'))
    if obs and r.get('station'):
        obs += newest_tides(r['station'], obs[-1][0])
    if not obs or now - obs[-1][0] > OBS_MAX_AGE:
        raise ValueError(f'no recent reading (last: {obs[-1][0] if obs else None})')
    # one bad reading between two good ones (Hartford, Dec 26, 2026: 16.8, 7.4, 16.8 ft) is left off
    odd = lambda a, b, c: abs(b[1] - a[1]) > 2 and abs(b[1] - c[1]) > 2 and abs(a[1] - c[1]) < .5 and c[0] - a[0] <= dt.timedelta(hours=1)
    obs = [p for i, p in enumerate(obs) if not (0 < i < len(obs) - 1 and odd(obs[i - 1], p, obs[i + 1]))]
    t_obs, v_obs = obs[-1]
    coast = r.get('kind') == 'coast'
    t0 = t_obs - PAST
    obs = [p for p in obs if p[0] >= t0]
    fc = [p for p in points(flow.get('forecast')) if p[0] > t_obs]
    t1 = max(fc[-1][0] if fc else t_obs, t_obs + dt.timedelta(hours=24))
    peak_t, peak = max(fc, key=lambda p: p[1]) if fc else (None, None)
    if coast and fc:   # a tide that is already falling is not a high tide: use the highest real one still to come
        seq = [(t_obs, v_obs)] + fc
        tops = [b for a, b, c in zip(seq, seq[1:], seq[2:]) if b[1] > a[1] and b[1] >= c[1]]
        if tops:
            peak_t, peak = max(tops, key=lambda p: p[1])
    rising = bool(fc) and peak_t == fc[-1][0] and peak > (fc[-2][1] if len(fc) > 1 else v_obs)

    cat = lambda v: next((k for k in ('major', 'moderate', 'minor') if v >= stages.get(k, 1e9)), None)
    rank = [None, 'minor', 'moderate', 'major'].index
    now_c, fc_c = cat(v_obs), cat(peak) if fc else None
    level = max(now_c, fc_c, key=rank)

    # once a river has peaked, its crest is the highest reading so far, not a lower forecast point
    hi_t, hi = max(obs, key=lambda p: p[1])
    mark, crested = bool(fc), False       # mark: show the crest box and dot
    box_t, box_v = peak_t, peak
    if not coast and fc and peak < hi and rank(fc_c) <= rank(now_c):
        crested = hi_t > obs[0][0] and hi > v_obs and (cat(hi) is not None or hi - obs[0][1] >= 1)
        mark = crested
        if crested:
            box_t, box_v = hi_t, hi

    past = r.get('crest') and coast and cat(hi) and hi > v_obs and hi_t > obs[0][0]   # label a flood tide that already crested

    # vertical scale: each flood stage gets a band of the same height
    order = sorted(stages, key=stages.get)
    base = Y0 + BAND * len(order)
    vals = [v for _, v in obs + fc]
    lo = min(min(vals), stages['minor'] - 1)
    last = stages[order[-1]]
    gap = last - stages[order[-2]] if len(order) > 1 else 2
    knots = [(lo, Y1 - (24 if coast else 40))] + [(stages[k], base - i * BAND) for i, k in enumerate(order)]
    knots.append((max(last + max(1, gap), last + (max(vals) - last) * 1.35), Y0))

    def Y(v):
        for (a, ya), (b, yb) in zip(knots, knots[1:]):
            if v <= b or b == knots[-1][0]:
                return ya + (yb - ya) * (v - a) / (b - a)
    XS = lambda s: X0 + (X1 - 30 - X0) * (s - t0.timestamp()) / (t1 - t0).total_seconds()
    X = lambda t: XS(t.timestamp())

    im = Image.open(A / ('base_alert.png' if level else 'base.png')).convert('RGB')
    if FULL_SCREEN:   # the navy panel in the base picture stops at x=1300
        ImageDraw.Draw(im).rectangle((1300, Y0, X1 - 1, 804), fill=NAVY)
    tx = max(1030, 640 + width('title', r['river']) / 2)   # long names stay clear of the logo
    write(im, 'title', r['river'], tx, 77, NAVY)
    write(im, 'sub', r['place'], tx, 141, NAVY)

    # chart art, drawn at 3x and scaled down so lines are smooth
    K = 3
    ox, oy, W, H = 82, 196, X1 - 82, 530
    big = im.crop((ox, oy, ox + W, oy + H)).resize((W * K, H * K))
    g = ImageDraw.Draw(big)
    P = lambda x, y: ((x - ox) * K, (y - oy) * K)
    for i, k in enumerate(order):
        g.rectangle((*P(82, base - (i + 1) * BAND), *P(X1, base - i * BAND)), fill=STAGE[k][0])
    midnight = t0.replace(hour=0, minute=0, second=0, microsecond=0)
    veil = Image.new('L', big.size)
    vd = ImageDraw.Draw(veil)
    day = midnight + dt.timedelta(days=1)
    while day < t1:
        vd.line((*P(X(day), Y0), *P(X(day), Y1)), fill=72, width=3 * K); day += dt.timedelta(days=1)
    big.paste(Image.new('RGB', big.size, WHITE), (0, 0), veil)
    for i in range(1, len(order)):
        g.line((*P(82, base - i * BAND), *P(X1, base - i * BAND)), fill=NAVY, width=5 * K)
    g.line((*P(X0, Y0), *P(X0, base)), fill=NAVY, width=5 * K)
    g.line((*P(82, base), *P(X1, base)), fill=WHITE, width=5 * K)
    g.line((*P(X0, Y1), *P(X1, Y1)), fill=WHITE, width=4 * K)

    def stroke(q, w, col):
        g.line(q, fill=col, width=w * K, joint='curve')
        for x, y in q:   # a round joint at every point, so the outline has no cracks
            g.ellipse((x - w * K / 2, y - w * K / 2, x + w * K / 2, y + w * K / 2), fill=col)

    def dot(x, y, *rings):
        for rad, col in rings:
            cx, cy = P(x, y)
            g.ellipse((cx - rad * K, cy - rad * K, cx + rad * K, cy + rad * K), fill=col)
    path_o = [(X(t), Y(v)) for t, v in obs]
    path_f = [(XS(s), Y(v)) for s, v in smooth([(t_obs, v_obs)] + fc)] if fc else []
    for w, cf, co in ((22, NAVY, NAVY), (12, SKY, WHITE)):
        if fc:
            stroke([P(*p) for p in path_f], w, cf)
        stroke([P(*p) for p in path_o], w, co)
    nx, ny = X(t_obs), Y(v_obs)
    dots = [(nx, ny)]
    box_c = cat(box_v) if mark else None
    fill, ink = STAGE[box_c] if box_c else (SKY, NAVY)       # forecast box and dot: flood stage color
    if mark:
        px, py = X(box_t), Y(box_v)
        dots.append((px, py))
        dot(px, py, (27, NAVY), (23, WHITE), (16, fill))
    if past:
        cx, cy = X(hi_t), Y(hi)
        dots.append((cx, cy))
        dot(cx, cy, (27, NAVY), (23, WHITE), (16, STAGE[cat(hi)][0]))
    dot(nx, ny, (20, NAVY), (15, WHITE))
    im.paste(big.resize((W, H), Image.LANCZOS), (ox, oy))
    d = ImageDraw.Draw(im)

    for i, k in enumerate(order):
        mid = base - (i + .5) * BAND
        write(im, 'label', k.upper(), X0 - 18, mid - 18, STAGE[k][1], 'r')
        write(im, 'feet', f'{ft(stages[k])} FT', X0 - 18, mid + 22, STAGE[k][1], 'r')
    write(im, 'label', 'NORMAL', X0 - 18, (base + Y1) / 2, WHITE, 'r')
    day = midnight
    while day < t1:   # day names, only where the day has room
        a, b = max(X0, X(day)), min(X1, X(day + dt.timedelta(days=1)))
        s = f'{day:%a}'.upper()
        if width('day', s) + 6 < b - a:
            write(im, 'day', s, (a + b) / 2, Y1 + 42, WHITE)
        day += dt.timedelta(days=1)

    hits = lambda b, o: b[0] < o[2] and b[2] > o[0] and b[1] < o[3] and b[3] > o[1]
    taken = []
    if coast:   # current tide: a small tag on the bottom edge, straight below its dot
        y = ny + 24
        while y < Y1 - 52:
            d.line((nx, y, nx, min(y + 6, Y1 - 50)), fill=WHITE, width=4); y += 15
        s = f'{v_obs:.1f} FT AT {clock(t_obs)[:-4]}'
        w = width('tag', s) + 28
        x = nx - 3 if nx - 3 + w < X1 else nx + 3 - w
        d.rectangle((x, Y1 - 50, x + w, Y1), fill=WHITE)
        write(im, 'tag', s, x + w / 2, Y1 - 25, NAVY)
        taken.append((x, Y1 - 50, x + w, Y1))

    # number boxes: the nearest spot that keeps clear of the line and the dots
    line = path_o + path_f
    line = [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for a, b in zip(line, line[1:])
            for n in [max(1, round(math.dist(a, b) / 6))] for i in range(n)]
    boxes = []
    if mark:
        same = [t for t, v in (obs if crested else fc) if v == box_v and dt.timedelta(0) <= t - box_t <= dt.timedelta(hours=2)][-1]
        when = clock(box_t)
        if not crested and same != box_t and f'{same:%p%a}' == f'{box_t:%p%a}':
            when = f'{box_t.hour % 12 or 12}-{clock(same)}'
        boxes.append((px, py, f'{box_v:.1f} FT', ('CRESTED ' if crested else 'STILL RISING ' if rising else 'HIGH TIDE ' if coast else 'CREST ') + when, fill, ink))
    if not coast:
        boxes.append((nx, ny, f'NOW {v_obs:.1f} FT', f'AT {clock(t_obs)[:-4]}', NAVY, WHITE))
    if past:
        boxes.append((cx, cy, f'{hi:.1f} FT', 'CRESTED ' + clock(hi_t), *STAGE[cat(hi)]))
    placed = []
    def edge(c, b):   # nearest point of box b to dot c
        return min(max(c[0], b[0]), b[2]), min(max(c[1], b[1]), b[3])

    def spots(cx, cy, s1, s2):
        w, h = max(width('num', s1), width('when', s2)) + 40, 118
        out = []
        for x in range(X0 + 10, int(X1 - w) - 7, 14):
            for y in range(Y0 + 8, Y1 - h - 5, 14):
                b = (x, y, x + w, y + h)
                gap = math.dist((cx, cy), edge((cx, cy), b))
                if gap < 30:
                    continue
                cost = gap + .12 * abs(x + w / 2 - cx) + (14 if y > cy else 0)
                cost += 5000 * sum(hits(b, (o[0] - 8, o[1] - 8, o[2] + 8, o[3] + 8)) for o in taken)
                cost += 5000 * any(hits(b, (q[0] - 30, q[1] - 30, q[0] + 30, q[1] + 30)) for q in dots)
                cost += 40 * sum(b[0] - 13 < qx < b[2] + 13 and b[1] - 13 < qy < b[3] + 13 for qx, qy in line)
                out.append((cost, b, gap))
        return sorted(out)[:500]

    def crosses(c, b, gap, others):   # would the joining line run through something else?
        if gap <= 60:
            return False
        ex, ey = edge(c, b)
        return any(o[0] - 10 < c[0] + (ex - c[0]) * i / 20 < o[2] + 10 and o[1] - 10 < c[1] + (ey - c[1]) * i / 20 < o[3] + 10
                   for i in range(21) for o in others)

    def rides(c, b, gap):   # would the joining line run along the river line?
        if gap <= 60:
            return False
        ex, ey = edge(c, b)
        way = [(c[0] + (ex - c[0]) * i / 12, c[1] + (ey - c[1]) * i / 12) for i in range(5, 13)]
        return any(math.dist(q, p) < 12 for q in way for p in line)
    opts = [spots(*x[:4]) for x in boxes]
    if len(boxes) == 2:   # place both together, so neither one crowds the other
        pick, low = None, math.inf
        for ca, ba, ga in opts[0]:
            if ca + opts[1][0][0] >= low:
                break
            for cb, bb, gb in opts[1]:
                if ca + cb >= low:
                    break
                if hits(ba, (bb[0] - 24, bb[1] - 24, bb[2] + 24, bb[3] + 24)):
                    continue
                if ca + cb < low:
                    a, c = boxes[0], boxes[1]
                    near = lambda q: (q[0] - 18, q[1] - 18, q[0] + 18, q[1] + 18)
                    cost = ca + cb + 400 * (crosses(a[:2], ba, ga, [bb, near(c)]) + crosses(c[:2], bb, gb, [ba, near(a)]))
                    cost += 150 * ((a[0] < c[0]) != (ba[0] + ba[2] < bb[0] + bb[2]))      # same left-to-right order as the dots
                    cost += 250 * (rides(a[:2], ba, ga) + rides(c[:2], bb, gb))
                if cost < low:
                    pick, low = ((ba, ga), (bb, gb)), cost
        pick = pick or [o[0][1:] for o in opts]
    else:
        pick = [o[0][1:] for o in opts]
    for (cx, cy, s1, s2, bg, fg), (b, gap) in zip(boxes, pick):
        if gap > 60:   # away from its dot: join them with a line
            ex, ey = edge((cx, cy), b)
            k = 27 / gap
            d.line((cx + (ex - cx) * k, cy + (ey - cy) * k, ex, ey), fill=WHITE, width=5)
        placed.append((b, s1, s2, bg, fg))
    for b, s1, s2, bg, fg in placed:   # boxes go on last, so a joining line never crosses a number
        d.rectangle(b, fill=bg, outline=WHITE, width=6)
        write(im, 'num', s1, (b[0] + b[2]) / 2, b[1] + 42, fg)
        write(im, 'when', s2, (b[0] + b[2]) / 2, b[1] + 91, fg)

    # headline box under the chart, in the flood stage color
    if rank(fc_c) > rank(now_c):
        head = f'{fc_c} FLOODING FORECAST'.upper()
    elif now_c:
        head = f'{now_c} FLOODING NOW'.upper()
    else:
        head = f'NO FLOODING THROUGH {clock(fc[-1][0])}' if fc else 'NO FLOODING NOW'
    bg, fg = STAGE[level] if level else (NAVY, WHITE)
    d.rectangle((82, 804, X1 - 1, 919), fill=bg, outline=WHITE, width=5)
    write(im, 'head', head, (82 + X1) / 2, 862, fg)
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
