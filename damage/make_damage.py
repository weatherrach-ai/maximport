"""Storm damage reports in Connecticut, from National Weather Service Local Storm Reports (LSR) through Iowa State.

python damage/make_damage.py OUTFOLDER     (pip install pillow)
Shows wind, tornado, lightning and hail damage reports. Gusts, rain, snow and flooding are left out.
Same look as the NWS alert map in the style guide. The panel lists up to 8 towns (the most serious, newest first). Every report gets a dot. status.json lists them all with the original wording.
Exit code 3 means the time window in damage.json is over. If the feed fails it stops with an error and the last picture stays up.
"""
import json,math,re,sys,time,urllib.request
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
# ---------- drawing (same map math as storm/make_totals.py) ----------
M=LET['map'];MU=(-72.74598257383484,45.58912906387735);PR=((591.1950007034916,1.9084694011581835,.0032515351138717266),(100.17970812435033,-497.04798286389195,.10364603745529377),(929.2988222155964,612.8613750272591,1))
def xy(la,lo):
    v=(lo-MU[0],180/math.pi*math.log(math.tan(math.pi/4+la*math.pi/360))-MU[1],1);r=[sum(v[i]*PR[i][j] for i in range(3)) for j in range(3)]
    return M['x']+(r[0]/r[2]-M['sx'])*M['z'],M['y']+(r[1]/r[2]-M['sy'])*M['z']
SHEET={k:Image.open(A/f'{k}.png') for k in LET['styles']}
clean=lambda s:''.join(c for c in s if c in LET['chars'])
def width(st,s):m=LET['styles'][st];return sum(m['adv'][c]+m['kern'].get(s[i:i+2],0) for i,c in enumerate(s))
def text(im,st,s,x,y,color,align='l'):
    s=clean(s);m=LET['styles'][st];x-=width(st,s)*dict(l=0,m=.5,r=1)[align];sh=SHEET[st]
    for i,c in enumerate(s):
        k=LET['chars'].index(c);g=sh.crop((k*m['cell'],0,(k+1)*m['cell'],sh.height));im.paste(color,(round(x)-m['pad'],round(y-sh.height/2)),g);x+=m['adv'][c]+m['kern'].get(s[i:i+2],0)
fit=lambda s,w,*st:next((k for k in st if width(k,clean(s))<=w),st[-1])
CITY={'HARTFORD':(41.764,-72.683),'NEW HAVEN':(41.31,-72.925),'DANBURY':(41.395,-73.454),'WATERBURY':(41.556,-73.041),'TORRINGTON':(41.80,-73.121),'BRIDGEPORT':(41.19,-73.19),'NORWICH':(41.524,-72.076),'STORRS':(41.808,-72.25),'MIDDLETOWN':(41.56,-72.65),'PUTNAM':(41.915,-71.91)}
SHIELD=[(118,710,186,768),(600,475,654,525),(868,507,936,558),(747,666,800,718),(816,288,870,336)] # interstate signs drawn on the map
def free(x,y,p,w,h,used):
    """the line from the dot to its label crosses nothing"""
    a,b=min(max(x,p[0]),p[0]+w),min(max(y,p[1]),p[1]+h);n=12;D=math.hypot(a-x,b-y) or 1
    return all(not(u[0]<x+(a-x)*k/n<u[2] and u[1]<y+(b-y)*k/n<u[3]) for k in range(n+1) if D*k/n>17 for u in used if not(u[0]<=x<=u[2] and u[1]<=y<=u[3]))
def spot(x,y,w,h,used,near):
    """a place beside a dot for its label: right, left, below, above, then the corners"""
    for g in near:
        for a,b in((x+g,y-h/2),(x-g-w,y-h/2),(x-w/2,y+g),(x-w/2,y-g-h),(x+g,y+g/2),(x+g,y-g/2-h),(x-g-w,y+g/2),(x-g-w,y-g/2-h)):
            if a>=90 and b>=204 and a+w<=1074 and b+h<=972 and all(a+w+5<u[0] or u[2]+5<a or b+h+5<u[1] or u[3]+5<b for u in used) and free(x,y,(a,b),w,h,used):return a,b
def dots(im,P):
    z=3;o=Image.new('RGBA',(1920*z,1080*z),(0,0,0,0));d=ImageDraw.Draw(o)
    for a,b,k in P:
        if k:d.line([v*z for v in(a,b,*k)],fill=WHITE,width=3*z)
    for a,b,_ in P:
        for q,c in((14,NAVY),(11,WHITE),(8,RED)):d.ellipse(((a-q)*z,(b-q)*z,(a+q)*z,(b+q)*z),fill=c)
    o=o.resize((1920,1080),Image.LANCZOS);im.paste(o,(0,0),o)
def draw(R):
    im=Image.open(A/'base.png').convert('RGB');n=len(R);by={}
    for r in R:r['x'],r['y']=xy(r['lat'],r['lon']);by.setdefault(r['town'],[]).append(r)
    B=[]
    for t,L in by.items():
        top=max(L,key=lambda r:(r['score'],r['time']));B.append(dict(town=t,top=top,n=len(L),last=max(r['time'] for r in L),x=top['x'],y=top['y']))
    shown=sorted(B,key=lambda b:(b['top']['score'],b['last']),reverse=True)[:8] # the most serious, listed newest first
    if len(B)>8:shown=shown[:7]
    shown.sort(key=lambda b:b['last'],reverse=True)
    # map: a red dot for every report, a tag for every town in the list
    used=[(r['x']-15,r['y']-15,r['x']+15,r['y']+15) for r in R]+SHIELD;tags=[];lead={}
    for b in sorted(shown,key=lambda b:-b['y']):
        w=width('tag',clean(b['town']))+20;p=spot(b['x'],b['y'],w,36,used,(21,34,50,75,110))
        if p:
            used.append((p[0],p[1],p[0]+w,p[1]+36));tags.append((b['town'],*p,w));cx,cy=min(max(b['x'],p[0]),p[0]+w),min(max(b['y'],p[1]),p[1]+36)
            if math.hypot(cx-b['x'],cy-b['y'])>26:lead[b['town']]=(cx,cy);used.append((min(cx,b['x'])-2,min(cy,b['y'])-2,max(cx,b['x'])+2,max(cy,b['y'])+2))
    for c,(la,lo) in CITY.items():
        x,y=xy(la,lo);w=width('city',c)
        if c in by or any(u[0]-6<x+w/2 and x-w/2<u[2]+6 and u[1]-4<y+13 and y-13<u[3]+4 for u in used):continue
        for dx in(-2,0,2):
            for dy in(-2,0,2):text(im,'city',c,x+dx,y+dy,NAVY,'m')
        text(im,'city',c,x,y,WHITE,'m')
    dots(im,[(r['x'],r['y'],lead.get(r['town']) if any(b['top'] is r for b in shown) else None) for r in R]);d=ImageDraw.Draw(im)
    for t,x,y,w in tags:d.rectangle((round(x),round(y),round(x+w)-1,round(y)+35),fill=NAVY);text(im,'tag',t,x+10,y+18,WHITE)
    # panel
    X,X2,Y,Y2=1104,1826,192,984;d.rectangle((X,Y,X2-1,Y+69),fill=NAVY);text(im,'bar',f"{n} REPORT{'' if n==1 else 'S'} • AS OF {clock(NOW)}" if n else f'AS OF {clock(NOW)}',(X+X2)/2,Y+35,WHITE,'m')
    if not R:d.rectangle((X,Y+80,X2-1,Y+260),fill=WHITE);text(im,'h2','NO DAMAGE REPORTS',(X+X2)/2,Y+170,NAVY,'m');return im,[]
    more=n-sum(b['n'] for b in shown);k=len(shown)+(more>0);G=10;H=min(170,(Y2-Y-70-G*k)/k);y=Y+70+G
    for b in shown:
        r=b['top'];T,B_=round(y),round(y+H);d.rectangle((X,T,X2-1,B_-1),fill=WHITE);d.rectangle((X,T,X+13,B_-1),fill=LIGHT)
        when=f"{b['n']} REPORTS • LAST {clock(b['last'])}" if b['n']>1 else clock(r['time'])
        extra=when+(' • '+r['detail'] if r['detail'] else '');i=X+36;w=X2-i-20
        if H>150:text(im,'t1',b['town'],i,y+H*.21,BLUE);text(im,fit(r['headline'],w,'h1','h2'),r['headline'],i,y+H*.52,NAVY);text(im,'t1',extra if width('t1',clean(extra))<=w else when,i,y+H*.83,NAVY)
        elif H>115:text(im,'t2',b['town'],i,y+H*.18,BLUE);text(im,fit(r['headline'],w,'h2','h3'),r['headline'],i,y+H*.51,NAVY);text(im,'t2',extra if width('t2',clean(extra))<=w else when,i,y+H*.84,NAVY)
        else:
            text(im,'t2',b['town'],i,y+H*.29,BLUE);wt=width('t2',clean(b['town']));text(im,'t2',when if width('t2',clean(when))+wt+30<=w else clock(b['last']),X2-20,y+H*.29,NAVY,'r')
            wd=width('t2',r['detail'])+20 if r['detail'] else 0;keep=wd and width('h4',r['headline'])+wd<=w
            text(im,fit(r['headline'],w-(wd if keep else 0),'h3','h4'),r['headline'],i,y+H*.7,NAVY)
            if keep:text(im,'t2',r['detail'],X2-20,y+H*.72,NAVY,'r')
        y+=H+G
    if more>0:d.rectangle((X,round(y),X2-1,round(y+H)-1),fill=NAVY);text(im,'h3',f"+{more} MORE REPORT{'' if more==1 else 'S'} ON THE MAP",(X+X2)/2,y+H/2,LIGHT,'m')
    return im,[b['town'] for b in shown]
def main():
    if not START<=NOW<=END+timedelta(minutes=4):print('Outside the times in damage.json. Nothing changed.');sys.exit(3)
    out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True);R=reports();im,shown=draw(R)
    im.save(out/'damage-reports.jpg',quality=90,subsampling=0)
    keep=[{**{k:r[k] for k in('town','place','lat','lon','headline','detail','type','remark','source')},'time':r['time'].astimezone(E).isoformat(timespec='minutes')} for r in R]
    (out/'status.json').write_text(json.dumps(dict(checked=NOW.astimezone(E).isoformat(timespec='minutes'),end=END.isoformat(),boxes=shown,reports=keep),indent=1))
    print('AS OF',clock(NOW),len(R),'reports');[print(' ',clock(r['time']),r['place'],'|',r['headline'],'|',r['detail'],'|',r['remark']) for r in R]
if __name__=='__main__':main()
