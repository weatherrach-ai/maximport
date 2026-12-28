"""Storm damage reports in Connecticut, from National Weather Service Local Storm Reports (LSR) through Iowa State.

python damage/make_damage.py OUTFOLDER     (pip install pillow)
Shows wind, tornado, lightning and hail damage reports. Gusts, rain, snow and flooding are left out.
One box per town, up to 10 (the most serious and newest). Every report gets a dot. status.json lists them all with the original wording.
Exit code 3 means the time window in damage.json is over. If the feed fails it stops with an error and the last picture stays up.
"""
import itertools,json,math,re,sys,time,urllib.request
from datetime import datetime,timedelta,timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from PIL import Image,ImageDraw
HERE=Path(__file__).resolve().parent;A=HERE/'assets';E=ZoneInfo('America/New_York');U=timezone.utc
CFG=json.loads((HERE/'damage.json').read_text());LET=json.loads((A/'letters.json').read_text())
NAVY,BLUE,LIGHT,WHITE,RED=(2,46,103),(40,93,163),(89,200,255),(255,255,255),(215,27,50)
START,END=(datetime.fromisoformat(CFG[k]).replace(tzinfo=E) for k in('start','end'));NOW=datetime.now(U)
clock=lambda t:t.astimezone(E).strftime('%-I:%M %p')
def get(u,n=3):
    for i in range(n):
        try:return urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'FOX61 storm damage map (github.com/weatherrach-ai/maximport)'}),timeout=45).read()
        except Exception:
            if i==n-1:raise
            time.sleep(5)
# ---------- wording ----------
def words(typ,r):
    """(seriousness, headline, detail) in a few plain words. Falls back to a general label, never guesses."""
    t=re.sub(r'\btrees? (?=limb|branch)','',' '.join((r or '').lower().split()));T=typ.upper()
    tree=re.search(r'\btrees?\b',t);limb=re.search(r'\b(limbs?|branch(es)?)\b',t);many=re.search(r'\btrees\b',t)
    on=lambda what:re.search(rf'\b(tree|trees|limb|limbs|branch|branches)\b[^.]*?\b(on|onto|into|on top of|struck|hit)\b (?:(?:a|an|the|top|of|two|several|multiple|parked|utility|power|occupied|moving)\s+)*({what})\b',t)
    if 'TORNADO' in T:h=(9,'TORNADO')
    elif on(r'houses?|homes?|residences?|buildings?|garages?|roofs?|apartments?'):
        m=on(r'houses?|homes?|residences?|buildings?|garages?|roofs?|apartments?')[3];h=(8,('TREES' if many else 'TREE' if tree else 'LIMB')+' ON '+('HOUSE' if re.match('house|home|resid',m) else 'GARAGE' if m[0]=='g' else 'BUILDING'))
    elif on(r'cars?|vehicles?|trucks?|vans?|suvs?|bus|automobiles?'):h=(7,('TREES' if many else 'TREE' if tree else 'LIMB')+' ON '+('CARS' if on(r'cars|vehicles|trucks') else 'CAR' if on('cars?') else 'VEHICLE'))
    elif re.search(r'\b(roof|siding|shingles|chimney|steeple)\b',t) and re.search('damag|blown|torn|off|collaps|peel',t):h=(6,'ROOF DAMAGE' if re.search('roof|shingle',t) else 'BUILDING DAMAGE')
    elif on(r'wires?|lines?|power ?lines?'):h=(5,('TREES' if many else 'TREE' if tree else 'LIMB')+' ON WIRES')
    elif on(r'poles?'):h=(5,('TREES' if many else 'TREE' if tree else 'LIMB')+' ON POLES')
    elif tree and re.search(r'\b(wires?|power ?lines?|lines)\b',t):h=(5,('TREES' if many else 'TREE')+' & WIRES DOWN')
    elif re.search(r'\bpoles?\b',t) and re.search('down|snap|broke',t):h=(5,'POLES DOWN' if 'poles' in t else 'POLE DOWN')
    elif re.search(r'\b(wires?|power ?lines?)\b',t) and 'down' in t:h=(4,'WIRES DOWN')
    elif tree and re.search(r'down|uproot|fell|fallen|snap|across|block|toppl',t):h=(4,'TREES DOWN') if many else (3,'TREE DOWN')
    elif limb:h=(2,'LIMBS DOWN')
    elif 'LIGHTNING' in T:h=(5,'LIGHTNING DAMAGE')
    elif 'HAIL' in T:h=(4,'HAIL DAMAGE')
    else:h=(3,'WIND DAMAGE')
    d='';s=h[0]
    if re.search(r'clos|block|impass',t) and not re.search(r'reopen|re-open|not (?:block|clos)|partial',t):
        n=re.search(r'\b(route|rt\.?|rte\.?|ct|sr|i|interstate|us)[ -]?(\d{1,3})\b',t)
        d=('I-' if n and n[1] in('i','interstate') else 'RT ')+n[2]+' CLOSED' if n and 'clos' in t else 'ROADS BLOCKED' if re.search(r'\broads\b',t) else 'ROAD BLOCKED';s+=.5
    return s,h[1],d
def reports():
    F=json.loads(get(f'https://mesonet.agron.iastate.edu/geojson/lsr.geojson?sts={START.astimezone(U):%Y-%m-%dT%H:%MZ}&ets={NOW+timedelta(minutes=10):%Y-%m-%dT%H:%MZ}&wfos=BOX,OKX,ALY'))['features'];got={}
    for f in F:
        p=f['properties'];T=p['typetext'].upper()
        if (p.get('state') or p.get('st'))!='CT' or not re.search(r'DMG|DAMAGE|TORNADO|LIGHTNING',T):continue
        if any(h.lower() in (p['city']+' '+(p['remark'] or '')).lower() for h in CFG['hide']):continue
        w=datetime.fromisoformat(p['valid'].replace('Z','+00:00'));w=w if w.tzinfo else w.replace(tzinfo=U)
        lo,la=f['geometry']['coordinates'][:2];s,h,d=words(T,p['remark'])
        r=dict(town=re.sub(r'^\d+(?:\.\d+)? [NSEW]+ ','',p['city'].strip()).upper(),place=p['city'].strip(),lat=la,lon=lo,time=w,score=s,headline=h,detail=d,type=T,remark=p['remark'],source=p['source'],product=p.get('product_id') or '')
        k=(p['valid'],p['city'],T) # a corrected report replaces the first one
        if k not in got or r['product']>=got[k]['product']:got[k]=r
    return sorted(got.values(),key=lambda r:r['time'])
# ---------- drawing ----------
M=LET['map'];mer=lambda la:180/math.pi*math.log(math.tan(math.pi/4+la*math.pi/360))
xy=lambda la,lo:((lo-M['lon'])*M['scale']+M['x'],M['y']-(mer(la)-mer(M['lat']))*M['scale'])
SHEET={k:Image.open(A/f'{k}.png') for k in LET['styles']}
clean=lambda s:''.join(c for c in s if c in LET['chars'])
def width(st,s):m=LET['styles'][st];return sum(m['adv'][c]+m['kern'].get(s[i:i+2],0) for i,c in enumerate(s))
def text(im,st,s,x,y,color,align='l'):
    s=clean(s);m=LET['styles'][st];x-=width(st,s)*dict(l=0,m=.5,r=1)[align];sh=SHEET[st]
    for i,c in enumerate(s):
        k=LET['chars'].index(c);g=sh.crop((k*m['cell'],0,(k+1)*m['cell'],sh.height));im.paste(color,(round(x)-m['pad'],round(y-sh.height/2)),g);x+=m['adv'][c]+m['kern'].get(s[i:i+2],0)
fit=lambda s,w,*st:next((k for k in st if width(k,clean(s))<=w),st[-1])
W,HB,TOP,BOT,GAP=372,130,240,976,20 # box size, and the part of the screen above the bug and crawl
def cross(a,b):
    o=lambda p,q,r:(q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
    return o(*a,b[0])*o(*a,b[1])<0 and o(*b,a[0])*o(*b,a[1])<0
def stack(ys):
    """box tops as near as possible to their towns without touching"""
    n=len(ys);t=[min(max(y-HB/2,TOP),BOT-HB) for y in ys]
    for _ in range(300):
        for i in range(n-1):
            o=t[i]+HB+GAP-t[i+1]
            if o>0:t[i]-=o/2;t[i+1]+=o/2
        t=[min(max(v,TOP+i*(HB+GAP)),BOT-HB-(n-1-i)*(HB+GAP)) for i,v in enumerate(t)]
    return t
def layout(B):
    """left or right for each box, then the order with the fewest crossed lines"""
    B=sorted(B,key=lambda b:b['x']);n=len(B);k=sum(b['x']<960 for b in B);k=min(max(k,n-5),5);out=[]
    for side,L in((0,B[:k]),(1,B[k:])):
        best=None;ex=82+W if side==0 else 1826-W
        for q in itertools.permutations(L):
            t=stack([b['y'] for b in q]);ln=[((ex,y+HB/2),(b['x'],b['y'])) for b,y in zip(q,t)]
            hit=sum(math.hypot(b['x']-c['x'],b['y']-c['y'])>1 and seg(b['x'],b['y'],*l)<16 for l,c in zip(ln,q) for b in B)
            c=5000*sum(cross(a,b) for a,b in itertools.combinations(ln,2))+3000*hit+sum(math.dist(*l) for l in ln)
            if best is None or c<best[0]:best=(c,q,t,ln)
        for b,y,l in zip(best[1],best[2],best[3]):out.append((b,82 if side==0 else 1826-W,y,l))
    return out
def seg(x,y,a,b):
    dx,dy=b[0]-a[0],b[1]-a[1];t=max(0,min(1,((x-a[0])*dx+(y-a[1])*dy)/((dx*dx+dy*dy) or 1)));return math.hypot(x-a[0]-t*dx,y-a[1]-t*dy)
CITY={'HARTFORD':(41.764,-72.683),'NEW HAVEN':(41.31,-72.925),'DANBURY':(41.395,-73.454),'WATERBURY':(41.556,-73.041),'TORRINGTON':(41.80,-73.121),'BRIDGEPORT':(41.19,-73.19),'NORWICH':(41.524,-72.076),'STORRS':(41.808,-72.25),'MIDDLETOWN':(41.56,-72.65),'PUTNAM':(41.915,-71.91)}
def smooth(im,shapes):
    """lines and dots drawn at 3x so the edges are clean"""
    z=3;o=Image.new('RGBA',(1920*z,1080*z),(0,0,0,0));d=ImageDraw.Draw(o);shapes(d,z);o=o.resize((1920,1080),Image.LANCZOS);im.paste(o,(0,0),o)
def draw(R):
    im=Image.open(A/'base.png').convert('RGB');n=len(R)
    text(im,'strip',f"{n} REPORT{'' if n==1 else 'S'} • AS OF {clock(NOW)}",1796,196,LIGHT,'r')
    by={}
    for r in R:r['x'],r['y']=xy(r['lat'],r['lon']);by.setdefault(r['town'],[]).append(r)
    B=[]
    for t,L in by.items():
        top=max(L,key=lambda r:(r['score'],r['time']));B.append(dict(town=t,top=top,n=len(L),last=L[-1]['time'],x=top['x'],y=top['y']))
    shown=sorted(B,key=lambda b:(b['top']['score'],b['last']),reverse=True)[:10];P=layout(shown) if shown else []
    for c,(la,lo) in CITY.items():
        x,y=xy(la,lo);w=width('city',c)/2+8
        if c in [b['town'] for b in shown] or any(abs(r['x']-x)<w+16 and abs(r['y']-y)<34 for r in R):continue
        if any(seg(x+k*w/4,y,*l)<20 for *_,l in P for k in range(-4,5)) or any(bx-10<x+w and x-w<bx+W+10 and by_-10<y<by_+HB+10 for _,bx,by_,_ in P):continue
        for dx,dy in((-2,0),(2,0),(0,-2),(0,2),(-2,-2),(2,2),(-2,2),(2,-2)):text(im,'city',c,x+dx,y+dy,(243,245,249),'m')
        text(im,'city',c,x,y,(74,94,128),'m')
    def shapes(d,z):
        for *_,(a,b) in P:d.line((a[0]*z,a[1]*z,b[0]*z,b[1]*z),fill=NAVY,width=4*z)
        for r in R:
            for q,c in((13,NAVY),(10,WHITE),(7,RED)):d.ellipse(((r['x']-q)*z,(r['y']-q)*z,(r['x']+q)*z,(r['y']+q)*z),fill=c)
    smooth(im,shapes);d=ImageDraw.Draw(im)
    for b,x,y,_ in P:
        y=round(y);d.rectangle((x,y,x+W-1,y+HB-1),fill=NAVY);r=b['top'];i=x+20;w=W-36
        text(im,fit(b['town'],w,'town','sub'),b['town'],i,y+27,LIGHT);text(im,fit(r['headline'],w,'big','mid','small'),r['headline'],i,y+66,WHITE)
        s=f"{b['n']} REPORTS • LAST {clock(b['last'])}" if b['n']>1 else clock(r['time'])+(' • '+r['detail'] if r['detail'] else '')
        text(im,'sub',s if width('sub',s)<=w else clock(r['time']),i,y+104,WHITE)
    if not R:
        d.rectangle((610,560,1310,680),fill=NAVY);text(im,'big','NO DAMAGE REPORTS YET',960,620,WHITE,'m')
    return im,[b['town'] for b in shown]
def main():
    if not START<=NOW<=END+timedelta(minutes=4):print('Outside the times in damage.json. Nothing changed.');sys.exit(3)
    out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True);R=reports();im,shown=draw(R)
    im.save(out/'damage-reports.jpg',quality=90,subsampling=0)
    keep=[{**{k:r[k] for k in('town','place','lat','lon','headline','detail','type','remark','source')},'time':r['time'].astimezone(E).isoformat(timespec='minutes')} for r in R]
    (out/'status.json').write_text(json.dumps(dict(checked=NOW.astimezone(E).isoformat(timespec='minutes'),end=END.isoformat(),boxes=shown,reports=keep),indent=1))
    print('AS OF',clock(NOW),len(R),'reports');[print(' ',clock(r['time']),r['place'],'|',r['headline'],'|',r['detail'],'|',r['remark']) for r in R]
if __name__=='__main__':main()
