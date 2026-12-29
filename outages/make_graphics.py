"""Builds outages-county.jpg and outages-town.jpg (1920x1080) for FOX61 Weather Impact.
Eversource numbers load automatically. United Illuminating numbers come from ui_numbers.txt."""
import json, math, re, sys, time, gzip, urllib.request, datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw

HERE = Path(__file__).parent
A = HERE / 'assets'
ET = ZoneInfo('America/New_York')
UI_MAX_AGE = dt.timedelta(minutes=80)   # older UI numbers are not used (80 so hourly updates never leave a gap)
EV_MAX_AGE = dt.timedelta(hours=2)      # older Eversource data: keep the last picture
BASE = 'https://outagemap.eversource.com/resources/data/external/interval_generation_data/'
UI_TOWNS = ['ANSONIA','BRIDGEPORT','DERBY','EAST HAVEN','EASTON','FAIRFIELD','HAMDEN','MILFORD','NEW HAVEN',
            'NORTH BRANFORD','NORTH HAVEN','ORANGE','SHELTON','STRATFORD','TRUMBULL','WEST HAVEN','WOODBRIDGE']
RAMP = ['#E8EEF6', '#BDE3FB', '#59C8FF', '#285DA3', '#022E67']
NODATA, NAVY, WHITE, LIGHT = '#A3B1CB', '#022E67', '#FFFFFF', '#59C8FF'
BREAKS = {'county': [1, 500, 2500, 10000], 'town': [1, 50, 250, 1000]}
# Over this many customers out, the red WEATHER IMPACT ALERT look is used
ALERT_OVER = 50_000
ALERT_RAMP = ['#E8EEF6', '#BDE3FB', '#59C8FF', '#285DA3', '#FFD83A', '#D71B32']
ALERT_BREAKS = {'county': [1, 500, 2500, 5000, 10000], 'town': [1, 50, 250, 1000, 2500]}
ALERT_NODATA = '#6F7C92'
COUNTY_FIT = {'TOLLAND': 102, 'MIDDLESEX': 118, 'FAIRFIELD': 128, 'WINDHAM': 130}
GEO = json.loads((A / 'geo.json').read_text())


def get(path):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(BASE + path, timeout=30) as r:
                raw = r.read()
            return json.loads(gzip.decompress(raw) if raw[:2] == b'\x1f\x8b' else raw)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(5)


def eversource():
    d = get('metadata.json')['directory']
    when = dt.datetime.strptime(get(d + '/data.json')['summaryFileData']['date_generated'], '%Y-%m-%dT%H:%M:%S%z')
    ct = get(d + '/report_conn.json')['file_data']['areas'][0]['areas'][0]
    if ct['area_name'] != 'CT':
        raise ValueError('Eversource file layout changed')
    towns = {t['area_name']: int(t['cust_a']['val']) for region in ct['areas'] for t in region['areas']}
    total = int(ct['cust_a']['val'])
    unknown = set(towns) - set(GEO['towns'])
    if unknown or len(towns) < 140 or abs(sum(towns.values()) - total) > max(25, total * .02):
        raise ValueError(f'Eversource numbers do not add up: {total} vs {sum(towns.values())}, unknown {unknown}')
    return towns, when.astimezone(ET)


def ui_numbers(now, text=None):
    """Returns (towns, time) or (None, reason)."""
    text = text if text is not None else (HERE / 'ui_numbers.txt').read_text()
    when, towns = None, {}
    for line in text.upper().splitlines():
        line = line.split('#')[0].strip()
        if not line:
            continue
        if line.startswith('TIME'):
            try:
                when = dt.datetime.strptime(' '.join(line.split(':', 1)[1].split()), '%m/%d/%Y %I:%M %p').replace(tzinfo=ET)
            except (ValueError, IndexError):
                return None, f'could not read the time line: {line}'
            continue
        m = re.fullmatch(r'([A-Z ]+?)[\s:]+([\d,]+)', line)
        if not m or m[1] not in UI_TOWNS or m[1] in towns:
            return None, f'could not read this line: {line}'
        towns[m[1]] = int(m[2].replace(',', ''))
    if when is None or len(towns) != len(UI_TOWNS):
        return None, 'the time line or a town is missing'
    if not dt.timedelta(minutes=-5) <= now - when <= UI_MAX_AGE:
        return None, f'the UI time ({when:%m/%d %I:%M %p}) is more than 80 minutes old'
    return towns, when


FILES = {':': 'colon', '/': 'slash', ',': 'comma'}
_cache = {}
def piece(style, s):
    k = f"{style}_{FILES.get(s, s.replace(' ', '_'))}"
    if k not in _cache:
        _cache[k] = Image.open(A / 't' / f'{k}.png').convert('L')
    return _cache[k]


def write(im, style, parts, x, y, color, align='c', gap=0, fit=None):
    """Place lettering pictures in a row; y is the vertical middle."""
    ps = [piece(style, p) for p in parts]
    w = sum(p.width for p in ps) + gap * (len(ps) - 1)
    if fit and w > fit:   # shrink to fit
        k = fit / w
        ps = [p.resize((max(1, round(p.width * k)), round(p.height * k)), Image.LANCZOS) for p in ps]
        w = sum(p.width for p in ps)
    x = x - w / 2 if align == 'c' else x
    for p in ps:
        im.paste(Image.new('RGB', p.size, color), (round(x), round(y - p.height / 2)), p)
        x += p.width + gap
    return w


def shade(v, kind, alert):
    """Fill color and readable text color for a count."""
    ramp, breaks = (ALERT_RAMP, ALERT_BREAKS) if alert else (RAMP, BREAKS)
    fill = ramp[sum(v >= b for b in breaks[kind])]
    return fill, WHITE if fill in ('#285DA3', '#022E67', '#D71B32') else NAVY


def graphic(kind, T, total, when, with_ui):
    alert = total > ALERT_OVER
    im = Image.open(A / f"{'alert' if alert else 'base'}_{kind}_{'all' if with_ui else 'ev'}.png").convert('RGB')
    X, Y = 82, 200
    C = {}
    for n, v in T.items():
        C[GEO['towns'][n]['county']] = C.get(GEO['towns'][n]['county'], 0) + v
    top = [t for t in sorted(T.items(), key=lambda t: (-t[1], t[0])) if t[1] > 0][:5]
    d = ImageDraw.Draw(im)
    shift = lambda ring: [(x + X, y + Y) for x, y in ring]
    if kind == 'county':
        for n, rings in GEO['counties'].items():
            for r in rings: d.polygon(shift(r), fill=shade(C.get(n, 0), kind, alert)[0])
    else:
        for n, t in GEO['towns'].items():
            v = T.get(n, 0)
            hide = not with_ui and n in UI_TOWNS and v == 0
            for r in t['rings']: d.polygon(shift(r), fill=(ALERT_NODATA if alert else NODATA) if hide else shade(v, kind, alert)[0])
    over = Image.open(A / f'over_{kind}.png').convert('RGBA')
    im.paste(over, (X, Y), over)
    if kind == 'county':
        for n, (x, y) in GEO['county_label'].items():
            c = shade(C.get(n, 0), kind, alert)[1]
            write(im, 'cname', [n], X + x, Y + y - 20, c, fit=106 if n == 'MIDDLESEX' else None)
            write(im, 'ccount', f'{C.get(n, 0):,}', X + x + (4 if n == 'TOLLAND' else 0), Y + y + 17, c, fit=COUNTY_FIT.get(n, 180))
    else:
        pins = [GEO['towns'][n]['c'] for n, _ in top]
        for n, (x, y) in GEO['cities'].items():
            if any(abs(px - x) < 85 and -62 < py - y < 30 for px, py in pins):
                continue
            c = Image.open(A / 't' / f"city_{n.replace(' ', '_')}.png").convert('RGBA')
            im.paste(c, (X + x - 130, Y + y - 60), c)
        # spread pins that would overlap
        for _ in range(40):
            for i in range(len(pins)):
                for j in range(i):
                    (ax, ay), (bx, by) = pins[i], pins[j]
                    g = math.hypot(ax - bx, ay - by) or .1
                    if g < 46:
                        s = (46 - g) / 2 / g
                        mx, my = ((ax - bx) or .1) * s, (ay - by) * s
                        pins[i], pins[j] = [ax + mx, ay + my], [bx - mx, by - my]
        for i, (x, y) in enumerate(pins):
            s = Image.new('L', (200, 200)); ImageDraw.Draw(s).ellipse((4, 4, 195, 195), fill=255)
            o = Image.new('L', (200, 200)); ImageDraw.Draw(o).ellipse((16, 16, 183, 183), fill=255)
            for mask, col in ((s, WHITE), (o, NAVY)):
                im.paste(Image.new('RGB', (48, 48), col), (round(X + x - 24), round(Y + y - 24)), mask.resize((48, 48), Image.LANCZOS))
            write(im, 'pin', [str(i + 1)], X + x, Y + y, WHITE)
    # right panel
    PX, PY = 1114, 200
    num = f'{total:,}'
    l1, l2 = ('WITHOUT POWER', 'IN CONNECTICUT') if with_ui else ('EVERSOURCE', 'CUSTOMERS OUT')
    nw = sum(piece('total', c).width for c in num)
    lw = max(piece('lab1', l1).width, piece('lab2', l2).width)
    x = PX + 356 - (nw + 36 + lw) / 2
    write(im, 'total', num, x, PY + 76, WHITE, 'l')
    write(im, 'lab1', [l1], x + nw + 36, PY + 56, WHITE, 'l')
    write(im, 'lab2', [l2], x + nw + 36, PY + 96, LIGHT, 'l')
    d = ImageDraw.Draw(im)
    for i, (n, v) in enumerate(top):
        y0 = PY + 198 + i * 86; x0 = PX + 20
        # the list matches the map key on the town map; on the county map it is one plain color
        fill, text = shade(v, 'town', alert) if kind == 'town' else ('#285DA3', WHITE)
        d.rectangle((x0, y0, x0 + 671, y0 + 75), fill=RAMP[0])
        d.rectangle((x0, y0, x0 + 71, y0 + 75), fill=NAVY)
        d.rectangle((x0 + 472, y0, x0 + 671, y0 + 75), fill=fill)
        write(im, 'rank', [str(i + 1)], x0 + 36, y0 + 38, WHITE)
        write(im, 'name', [n], x0 + 94, y0 + 38, NAVY, 'l', fit=366)
        write(im, 'val', f'{v:,}', x0 + 572, y0 + 38, text, fit=184)
    if not top:
        write(im, 'lab1', ['NO OUTAGES REPORTED'], PX + 356, PY + 400, NAVY)
    x = PX + 20
    for word in [['AS OF'], list(f"{when.hour % 12 or 12}:{when:%M}"), [f'{when:%p}'], [f'{when:%a}'.upper()], list(f'{when.month}/{when.day}')]:
        x += write(im, 'asof', word, x, PY + H_ASOF, NAVY, 'l') + 9
    return im

H_ASOF = 666

def combine(ev, ev_time, ui, ui_time):
    T = dict(ev)
    for n, v in (ui or {}).items():
        T[n] = T.get(n, 0) + v
    return T, sum(T.values()), min(ev_time, ui_time) if ui else ev_time


if __name__ == '__main__':
    out = Path(sys.argv[1] if len(sys.argv) > 1 else '.'); out.mkdir(exist_ok=True)
    now = dt.datetime.now(ET)
    ev, ev_time = eversource()
    if now - ev_time > EV_MAX_AGE:
        sys.exit(f'Eversource has not updated since {ev_time:%m/%d %I:%M %p}; keeping the last pictures')
    ui, info = ui_numbers(now)
    if ui is None:
        print('UI numbers not used:', info)
    T, total, when = combine(ev, ev_time, ui, info if ui else None)
    for kind in ('county', 'town'):
        graphic(kind, T, total, when, bool(ui)).save(out / f'outages-{kind}.jpg', quality=95, subsampling=0)
    print(f'{total:,} out as of {when:%I:%M %p}', '(Eversource + UI)' if ui else '(Eversource only)')
