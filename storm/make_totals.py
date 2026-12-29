"""Rain so far and peak gusts so far for Connecticut, from measurements only. No forecasts.

python storm/make_totals.py OUTFOLDER     (pip install pillow numpy eccodes)
Airports: raw METARs through Iowa State. Observers: NWS reports from Albany and New York, NWS storm reports, NWS co-op station.
Every run also reads the NWS public reports (PNS) from New York, Albany and Boston for peak gusts and for rain totals higher than the map's.
Gusts also use measured gusts in NWS storm reports and the local stations in storm.json (api.weather.gov), checked against their neighbors.
Color between towns: NOAA MRMS radar rainfall corrected to the airport gauges; gusts are blended between the reports.
Writes rain-so-far.jpg, peak-gusts-so-far.jpg and status.json (every number with its source and time).
If too much data is missing it stops with an error and the last pictures stay up.
"""
import csv,gzip,io,json,math,re,sys,time,urllib.request
from collections import Counter
from datetime import datetime,timedelta,timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np
from PIL import Image,ImageDraw
HERE=Path(__file__).resolve().parent;A=HERE/'assets';E=ZoneInfo('America/New_York');U=timezone.utc
CFG=json.loads((HERE/'storm.json').read_text());LET=json.loads((A/'letters.json').read_text());NAVY,BLUE,WHITE=(2,46,103),(40,93,163),(255,255,255)
START,END=(datetime.fromisoformat(CFG[k]).replace(tzinfo=E) for k in('start','end'));NOW=datetime.now(U)
def get(u,n=3):
    for i in range(n):
        try:return urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'FOX61 storm totals (github.com/weatherrach-ai/maximport)'}),timeout=60).read()
        except Exception:
            if i==n-1:raise
            time.sleep(5)
js=lambda u:json.loads(get(u))
clock=lambda t:t.astimezone(E).strftime('%-I:%M %p')
iso=lambda t:t.astimezone(U).isoformat(timespec='minutes')
# ---------- airports ----------
def airports():
    q='&'.join('station='+s for s in CFG['airports']);a,b=START.astimezone(U),NOW+timedelta(hours=1)
    t=get(f'https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?{q}&data=metar&sts={a:%Y-%m-%dT%H:%MZ}&ets={b:%Y-%m-%dT%H:%MZ}&tz=Etc/UTC&format=onlycomma&latlon=yes&report_type=3&report_type=4').decode()
    by={}
    for r in csv.DictReader(io.StringIO(t)):by.setdefault(r['station'],[]).append((datetime.strptime(r['valid'],'%Y-%m-%d %H:%M').replace(tzinfo=U),r['metar'],float(r['lat']),float(r['lon'])))
    out={}
    for s,R in by.items():
        R.sort();M=Counter(v.minute for v,*_ in R if v.minute>=50).most_common(1);M=M[0][0] if M else 53
        hr,g,gt={},0,None
        for v,m,*_ in R:
            p=re.search(r' P(\d{4})\b',m)
            if p:k=(v-timedelta(minutes=M+1)).replace(minute=0);hr[k]=max(hr.get(k,0),int(p[1])/100) # the gauge starts over after each hourly report
            peaks=[(int(x),v) for x in re.findall(r'\b\d{5}G(\d{2,3})KT',m)]
            for x,h in re.findall(r'PK WND \d{3}(\d{2,3})/(\d{2,4})',m):
                w=v.replace(minute=int(h[-2:]),hour=int(h[:2]) if len(h)==4 else v.hour);w-=timedelta(days=1)*(w>v+timedelta(minutes=5));peaks.append((int(x),w))
            for x,w in peaks:
                if g<x<100 and w>=START:g,gt=x,w
        out[s]=dict(lat=R[-1][2],lon=R[-1][3],rain=round(sum(hr.values()),2),last=R[-1][0],nogauge=' PNO' in R[-1][1],gust=round(g*1.15078),gt=gt)
    return out
# ---------- observers ----------
def km(a,b,c,d):return math.hypot(a-c,(b-d)*.75)*111
def reports():
    """(kind, place, value, time, provider) from the Connecticut part of NWS Albany and New York public reports"""
    out=[]
    for o in('OKX','ALY'):
        try:L=js(f'https://api.weather.gov/products/types/PNS/locations/{o}')['@graph']
        except Exception as e:print('reports',o,repr(e)[:100]);continue
        for x in L:
            if datetime.fromisoformat(x['issuanceTime'])<START:continue
            try:t=js(x['@id'])['productText']
            except Exception:continue
            ct=re.search(r'\.\.\.Connecticut\.\.\.(.*?)(?=\n\.\.\.(?:New York|New Jersey|Massachusetts|Vermont|Atlantic|Maritime|Long Island)[^\n]*\.\.\.|\n&&|\n\$\$)',t,re.S|re.I) # some reports come in all capitals
            if not ct:continue
            who={}
            for l in t.split('\n'): # rain tables list a location instead of who measured it; the data lines have both
                q=[z.strip() for z in l.split(',')]
                if 'CT' in q[:4]:
                    for i,z in enumerate(q[:-2]):
                        if q[i+1].lower()=='inch':who[(q[1].upper(),z)]=q[i+2]
            for l in ct[1].split('\n'):
                m=re.match(r'(.+?)\s+(\d+(?:\.\d+)?) (MPH|Inch|in)\s+(\d{4}) ([AP]M) (\d+)/(\d+)\s*(.*)',l.strip(),re.I)
                if m:
                    w=datetime.strptime(f'{NOW.astimezone(E).year} {m[6]} {m[7]} {m[4]} {m[5]}','%Y %m %d %I%M %p').replace(tzinfo=E)
                    if START<=w<=NOW+timedelta(minutes=10):out.append(('gust' if m[3].upper()=='MPH' else 'rain',m[1].strip(),float(m[2]),w,next((w for (h,z),w in who.items() if h==f'{m[4]} {m[5]}'.upper() and float(z)==float(m[2])),'automated station') if re.match(r'\d+\.\d+N/',m[8]) else m[8].strip()))
    try:L=js('https://api.weather.gov/products/types/PNS/locations/BOX')['@graph'] # Boston covers northern Connecticut; its wind reports are read from the data lines
    except Exception as e:print('reports BOX',repr(e)[:100]);L=[]
    for x in L:
        if datetime.fromisoformat(x['issuanceTime'])<START:continue
        try:t=js(x['@id'])['productText']
        except Exception:continue
        for l in t.split('\n'):
            q=[z.strip() for z in l.split(',')]
            if len(q)<10 or q[2]!='CT' or 'PKGUST' not in q or not q[4]:continue
            try:
                i=q.index('PKGUST');w=datetime.strptime(q[0]+' '+q[1],'%m/%d/%Y %I%M %p').replace(tzinfo=E)
                if START<=w<=NOW+timedelta(minutes=10) and q[i+2].lower()=='mph':out.append(('gust',q[4],float(q[i+1]),w,q[i+3]))
            except Exception:continue
    return out
TOWNS=json.loads((A/'ct_towns.json').read_text())
def pns(kind,ok=None):
    """[(town, lat, lon, value, time, source)], the highest gust ('gust') or rain total ('rain') for each Connecticut town in today's NWS public reports from New York (OKX), Albany (ALY) and Boston (BOX).
    Stations out on the water are left off, except the towns in gust_maritime in storm.json.
    Rain totals must pass ok(lat, lon, value), the radar check. Snow, ice and sleet tables are never read as rain."""
    up={n.upper():n for n in TOWNS};best={}
    for o,office in(('OKX','New York'),('ALY','Albany'),('BOX','Boston')):
        try:L=js(f'https://api.weather.gov/products/types/PNS/locations/{o}')['@graph']
        except Exception as e:print('PNS',kind,o,repr(e)[:100]);continue
        for x in L:
            if datetime.fromisoformat(x['issuanceTime'])<START:continue
            try:t=js(x['@id'])['productText']
            except Exception:continue
            rows=[];part='';wet=False
            for l in t.split('\n'):
                l=l.strip();h=re.fullmatch(r'\.\.\.(.+?)\.\.\.',l)
                if h:
                    if re.search(r'report|total|amount|snow|rain|precip|wind|gust|sleet|ice\b',h[1],re.I):wet=bool(re.search('rain|precip',h[1],re.I)) and not re.search(r'snow|sleet|\bice\b',h[1],re.I)
                    elif not re.search(r'county',h[1],re.I):part=h[1].strip().upper()
                    continue
                m=re.match(r'(.+?)\s+(\d+(?:\.\d+)?) '+('MPH' if kind=='gust' else r'(?:Inch|in)\b')+r'\s+(\d{4} [AP]M) (\d+/\d+)\s*(.*)',l,re.I) if kind=='gust' or wet else None
                if m and part in(('CONNECTICUT','MARITIME STATIONS') if kind=='gust' else ('CONNECTICUT',)):rows.append((m[1],float(m[2]),m[4]+' '+m[3],'automated station' if re.match(r'\d+\.\d+N/',m[5]) else m[5].strip(),part!='CONNECTICUT'));continue
                q=[z.strip() for z in l.split(',')]
                code=next((z for z in q[5:] if z in(('PKGUST',) if kind=='gust' else ('RAIN','HEAVY RAIN'))),None)
                if len(q)>9 and q[2]=='CT' and code and q[4]:
                    i=q.index(code)
                    if q[i+2].lower()==('mph' if kind=='gust' else 'inch'):rows.append((q[4],float(q[i+1]),q[0][:5]+' '+q[1],q[i+3],False))
            for place,v,w,who,sea in rows:
                m=re.fullmatch(r'(?:(\d+) ([NSEW]+) )?(.+?)(?: (?:AIRPORT|AP))?',place,re.I);n=up.get(m[3].upper())
                if not n or int(m[1] or 0)>4 or sea and n not in CFG.get('gust_maritime',[]) or not (20<=v<=130 if kind=='gust' else 0<v<20):continue
                try:w=datetime.strptime(f'{NOW.astimezone(E).year} {w}','%Y %m/%d %I%M %p').replace(tzinfo=E)
                except ValueError:continue
                if not START<=w<=NOW+timedelta(minutes=10):continue
                a,b=TOWNS[n];k,d=int(m[1] or 0)*1.609/111,(m[2] or '').upper();ns,ew=d.count('N')-d.count('S'),d.count('E')-d.count('W');z=math.hypot(ns,ew) or 1;a,b=a+k*ns/z,b+k*ew/z/.75
                if re.search('ASOS|AWOS',who,re.I) and any(n!=c and km(a,b,p,q)<6 for c,p,q,_ in PORTS):continue # the same airport under a neighbor's name
                if kind=='rain':
                    if ok(a,b,v) and (n not in best or v>best[n][3]):best[n]=(n,*TOWNS[n],round(v,2),w,f'{who}, {place}, in an NWS {office} report')
                    continue
                around=[g for c,p,q,g in AIR if km(a,b,p,q)<40]
                if around and v>max(around)+12:print('PNS gust far above its neighbors, left off',place,v);continue
                if n not in best or v>best[n][3]:best[n]=(n,*TOWNS[n],round(v),w,f'{who}, {place}, in an NWS {office} report')
    return list(best.values())
def near(place,town):
    """'2 SW Newtown', 'Newtown 3.1 NE' or 'Newtown', within 4 miles. Not 'New Canaan' for 'Canaan'."""
    m=re.fullmatch(rf'(?:(\d+) [NSEW]+ )?{town}(?: (\d+(?:\.\d)?) [NSEW]+)?',place,re.I);return bool(m) and float(m[1] or m[2] or 0)<=4
# ---------- extra gusts: NWS storm reports and local stations ----------
def storm_gusts(storm):
    """measured gusts in Connecticut from NWS storm reports: [(town, lat, lon, mph, time, source)]"""
    out=[]
    for f in storm:
        p=f['properties'];g=p.get('magf') or p.get('magnitude')
        if (p.get('state') or p.get('st'))!='CT' or not re.search('WND GST|WIND GUST',p['typetext'].upper()) or not g:continue
        if str(p.get('qualifier') or '').upper()=='E':continue # estimated, not measured
        w=datetime.fromisoformat(p['valid'].replace('Z','+00:00'));w=w if w.tzinfo else w.replace(tzinfo=U)
        if not START<=w<=NOW+timedelta(minutes=10) or not 20<=float(g)<=130:continue
        o,a=f['geometry']['coordinates'][:2];out.append((re.sub(r'^\d+(?:\.\d+)? [NSEW]+ ','',p['city']).strip(),a,o,round(float(g)),w,f"{p['source']}, {p['city']}, in an NWS storm report"))
    return out
def added_gusts():
    """gusts Rachel added by hand (gust_added in storm.json), only for the storm that starts on that date"""
    return [(x['town'],x['lat'],x['lon'],x['mph'],None,x['source']) for x in CFG.get('gust_added',[]) if x['storm']==f'{START:%Y-%m-%d}']
def local_gusts():
    """[(town, lat, lon, mph, time, source)], the best station for each town in storm.json that has recent data"""
    from concurrent.futures import ThreadPoolExecutor
    def one(k):
        try:F=json.loads(get(f'https://api.weather.gov/stations/{k}/observations?start={START.astimezone(U):%Y-%m-%dT%H:%M:%SZ}&limit=500',2))['features']
        except Exception as e:print('local station',k,repr(e)[:80]);return k,[]
        R=[]
        for f in F:
            p=f['properties'];g=p.get('windGust') or {}
            if g.get('value') is not None and g.get('qualityControl') not in('X','Q','B'):R.append((round(g['value']*.621371),datetime.fromisoformat(p['timestamp']),f['geometry']['coordinates']))
        return k,R
    C=CFG.get('gust_local',{})
    with ThreadPoolExecutor(6) as p:D=dict(p.map(one,[k for v in C.values() for k in v]))
    P=[(k,c[1],c[0],v) for k,R in D.items() if R for v,_,c in [max(R,key=lambda x:x[0])]];out=[]
    for n,ks in C.items():
        best=None
        for k in ks:
            R=D[k]
            if not R or NOW-max(x[1] for x in R)>timedelta(hours=3):continue
            for v,w,c in sorted(R,key=lambda x:(-x[0],x[1])):
                near_by=[q for j,a,o,q in P+AIR if j!=k and km(a,o,c[1],c[0])<40]
                if near_by and v>max(near_by)+12:continue # far above everything around it: skip that reading
                if not best or v>best[3]:best=(n,c[1],c[0],v,w,f'local station {k}, NWS feed')
                break
        if best:out.append(best)
    return out
AIR=[];PORTS=[] # places with gusts, and the airports
def box(n,v,x,y):
    x,y=82+(x-LET['geom']['sx'])*.94,194+(y-LET['geom']['sy'])*.94;w=max(width('tag',n.upper())+22,width('n74',str(v))+14)/2
    return x-w,y-54,x+w,y+55
def room(n,v,x,y,used):
    """a spot at or near the town where its label touches nothing, or None"""
    for dx,dy in sorted(((i*14,j*14) for i in range(-3,4) for j in range(-3,4)),key=lambda q:math.hypot(*q)):
        b=box(n,v,x+dx,y+dy)
        if b[0]>90 and b[1]>200 and b[2]<1550 and b[3]<970 and all(b[2]+10<u[0] or u[2]+10<b[0] or b[3]+8<u[1] or u[3]+8<b[1] for u in used):return [x+dx,y+dy]
def swap(n,v,x,y,have,pos,lab,shown,safe=()):
    """no open spot: the higher number wins. (spot, [lower towns to take off]), or None. Never takes off a town in always_show or safe (local stations cannot replace airports)."""
    best=None
    for dx,dy in((i*14,j*14) for i in range(-3,4) for j in range(-3,4)):
        b=box(n,lab(v),x+dx,y+dy)
        if not(b[0]>90 and b[1]>200 and b[2]<1550 and b[3]<970):continue
        hit=[k for k in have if not(b[2]+10<(u:=box(k,lab(have[k][2]),*pos[k]))[0] or u[2]+10<b[0] or b[3]+8<u[1] or u[3]+8<b[1])]
        if len(hit)>2 or any(k in CFG.get('always_show',[]) or k in safe or shown(have[k][2])>=shown(v) for k in hit):continue
        c=(len(hit),sum(have[k][2] for k in hit),math.hypot(dx,dy))
        if best is None or c<best[0]:best=(c,[x+dx,y+dy],hit)
    return best and best[1:]
# ---------- radar ----------
def radar():
    import eccodes as ec
    need=(NOW-START).total_seconds()/3600;h=next((x for x in(1,3,6,12,24,48,72) if x>=need),72);d=f'https://mrms.ncep.noaa.gov/2D/MultiSensor_QPE_{h:02d}H_Pass1/'
    f=sorted({x for x in re.findall(r'MRMS_[\w.\-]+?grib2\.gz',get(d).decode()) if 'latest' not in x})[-1]
    if NOW-datetime.strptime(re.search(r'(\d{8}-\d{6})',f)[1],'%Y%m%d-%H%M%S').replace(tzinfo=U)>timedelta(hours=4):raise RuntimeError('radar rainfall is old')
    g=ec.codes_new_from_message(gzip.decompress(get(d+f)));G=lambda k:ec.codes_get(g,k);v=ec.codes_get_values(g).reshape(G('Nj'),G('Ni'));la=G('latitudeOfFirstGridPointInDegrees')-.01*np.arange(G('Nj'));lo=G('longitudeOfFirstGridPointInDegrees')-360+.01*np.arange(G('Ni'))
    J,I=(la>40.3)&(la<43),(lo>-75.4)&(lo<-70.2);v=np.maximum(v[np.ix_(J,I)],0)/25.4;p=np.pad(v,2,mode='edge');s=sum(np.roll(np.roll(p,i,0),j,1) for i in range(-2,3) for j in range(-2,3))[2:-2,2:-2]/25
    la,lo=la[J],lo[I];print('radar',f);return lambda a,o:np.maximum(.03,s[np.clip(np.rint((la[0]-np.asarray(a))/.01).astype(int),0,len(la)-1),np.clip(np.rint((np.asarray(o)-lo[0])/.01).astype(int),0,len(lo)-1)])
def corrected(rad,gauges):
    C=[(a,o,math.log(max(.03,v)/float(rad(a,o)))) for a,o,v in gauges]
    def f(a,o):
        s,w=0,.02
        for b,c,r in C:q=1/(((a-b)**2+((o-c)*.75)**2)/.01+.15);s=s+q*r;w=w+q
        return rad(a,o)*np.exp(s/w)
    return f
def gauges():
    """rain since START at the river-network gauges in storm.json: NOAA HADS running totals and USGS 15-minute amounts. {town: (lat, lon, rain, last time, source)}"""
    L=CFG.get('rain_gauges',{});out={};a,b=START.astimezone(U),NOW+timedelta(hours=1);H={c['hads']:n for n,c in L.items() if 'hads' in c}
    def keep(n,v,t,s):
        if t and NOW-t<timedelta(hours=3) and v>0:out[n]=(L[n]['lat'],L[n]['lon'],round(v,2),t,s)
        else:print(n,'gauge is not current, left off',t,v)
    if H:
        try:
            t=get('https://mesonet.agron.iastate.edu/cgi-bin/request/hads.py?network=CT_DCP&what=txt&delim=comma&threshold=-99&'+'&'.join('stations='+x for x in H)+f'&sts={a-timedelta(hours=1):%Y-%m-%dT%H:%MZ}&ets={b:%Y-%m-%dT%H:%MZ}').decode();by={}
            for r in csv.DictReader(io.StringIO(t)):
                v=next((v for k,v in r.items() if k and k.startswith('PCI') and v not in('','M',None)),None)
                if v:by.setdefault(r['station'],[]).append((datetime.strptime(r['utc_valid'],'%Y-%m-%d %H:%M:%S').replace(tzinfo=U),float(v)))
            for s,n in H.items():
                R=sorted(by.get(s,[]));B=[x for x in R if x[0]<=a+timedelta(minutes=30)]
                if not B:print(n,'gauge has no reading at the start, left off');continue
                R=[x for x in R if x[0]>=B[-1][0]];D=[y[1]-x[1] for x,y in zip(R,R[1:])]
                if min(D,default=0)<-.02 or max(D,default=0)>1.5:print(n,'gauge jumped or was reset, left off');continue
                keep(n,R[-1][1]-R[0][1],R[-1][0],f'{s} river-network gauge (NOAA HADS)')
        except Exception as e:print('HADS',repr(e)[:100])
    for n,c in L.items():
        if 'usgs' not in c:continue
        try:
            V=[(datetime.fromisoformat(x['dateTime']),float(x['value'])) for q in js(f"https://waterservices.usgs.gov/nwis/iv/?format=json&sites={c['usgs']}&parameterCd=00045&startDT={a:%Y-%m-%dT%H:%MZ}")['value']['timeSeries'] for x in q['values'][0]['value']]
            V=[x for x in V if x[0]>START]
            if any(not 0<=v<1.5 for _,v in V):print(n,'gauge has a bad reading, left off');continue
            hrs=(V[-1][0]-START).total_seconds()/3600
            if len(V)<hrs*4*.9:print(n,'gauge is missing readings, left off');continue
            keep(n,sum(v for _,v in V),V[-1][0],f"USGS rain gauge {c['usgs']}")
        except Exception as e:print('USGS',n,repr(e)[:100])
    return out
# ---------- drawing (same math as style-guide/maps/storm-set/map.js) ----------
MU=(-72.74598257383484,45.58912906387735);P=np.array([[591.1950007034916,1.9084694011581835,.0032515351138717266],[100.17970812435033,-497.04798286389195,.10364603745529377],[929.2988222155964,612.8613750272591,1]]);INV=np.linalg.inv(P)
def px(lo,la):
    r=np.array([lo-MU[0],180/math.pi*math.log(math.tan(math.pi/4+la*math.pi/360))-MU[1],1])@P;return r[0]/r[2],r[1]/r[2]
def geo(x,y):
    r=np.stack([x,y,np.ones_like(x)],-1)@INV;return r[...,0]/r[...,2]+MU[0],(np.arctan(np.exp((r[...,1]/r[...,2]+MU[1])*np.pi/180))-np.pi/4)*360/np.pi
def shade(field,towns,scale,hold=0,at=None):
    """town numbers steer the colors: exact at each town, fading between"""
    X,Y=np.meshgrid((np.arange(240)+.5)*8,(np.arange(135)+.5)*8);lo,la=geo(X,Y);f=field(la,lo);s=w=0
    at=at or [px(o,a) for a,o,_ in towns] # where each town sits; gusts use the spot of the number on the map
    for (x,y),(a,o,v) in zip(at,towns):q=1/(((X-x)**2+(Y-y)**2)**1.5+1);s=s+q*(v-float(field(np.array(a),np.array(o))));w=w+q
    f=np.maximum(0,f+s/w)
    for _ in range(3):
        p=np.pad(f,2);o=np.pad(np.ones_like(f),2);R=[(i,j) for i in range(-2,3) for j in range(-2,3)];S=lambda z:sum(np.roll(np.roll(z,i,0),j,1) for i,j in R)[2:-2,2:-2];f=S(p)/S(o)
    if hold: # gusts: undo the smoothing near each town so its number sits on its own color
        Q=[(x,y,v+.7) for (x,y),(_,_,v) in zip(at,towns)];g=lambda x,y,u,w:np.exp(-((x-u)**2+(y-w)**2)/(2*hold**2))
        r=np.array([v-f[min(134,max(0,int(y/8))),min(239,max(0,int(x/8)))] for x,y,v in Q]);K=np.array([[g(x,y,u,w) for u,w,_ in Q] for x,y,_ in Q])
        for (x,y,_),k in zip(Q,np.linalg.solve(K+.02*np.eye(len(Q)),r)):f=f+k*g(X,Y,x,y)
    f=np.asarray(Image.fromarray(f.astype('f')).resize((960,540),Image.BILINEAR));rgb=np.zeros((540,960,4),'u1')
    for t,c in zip(scale['t'],scale['c']):rgb[f>=t]=[int(c[i:i+2],16) for i in(1,3,5)]+[255]
    g=LET['geom'];im=Image.fromarray(rgb,'RGBA').resize((1476,784),Image.BILINEAR,box=(g['sx']/2,g['sy']/2,(g['sx']+g['sw'])/2,(g['sy']+g['sh'])/2));land=Image.open(A/'land.png')
    im.putalpha(Image.fromarray((np.asarray(im.getchannel('A'),'f')*np.asarray(land,'f')/255*.86).astype('u1')));return im
SHEET={k:Image.open(A/f'{k}.png') for k in LET['styles']}
def text(im,st,s,x,y,color,face=None):
    """centered on x, y"""
    m=LET['styles'][st];adv=lambda i:m['adv'][s[i]]+m['kern'].get(s[i:i+2],0);x-=sum(adv(i) for i in range(len(s)))/2
    for i,c in enumerate(s):
        k=LET['chars'].index(c);sh=SHEET[face or st];g=sh.crop((k*m['cell'],0,(k+1)*m['cell'],sh.height));im.paste(color,(round(x)-m['pad'],round(y-sh.height/2)),g);x+=adv(i)
def width(st,s):m=LET['styles'][st];return sum(m['adv'][c]+m['kern'].get(s[i:i+2],0) for i,c in enumerate(s))
def draw(kind,field,T,asof):
    im=Image.open(A/f"frame_{kind}{'_final' if CFG.get('final') else ''}{'_alert' if CFG.get('alert') else ''}.png").convert('RGB');im.paste(L:=shade(field,[t[:3] for t in T.values()],LET['scales'][kind],*((75,[CFG['positions'][kind][n] for n in T]) if kind=='gust' else ())),(82,194),L);r=Image.open(A/'roads.png').convert('RGBA');im.paste(r,(82,194),r);d=ImageDraw.Draw(im);g=LET['geom']
    text(im,'sub',f"{CFG['name']} • REPORTS {'THROUGH' if CFG.get('final') else 'AS OF'} {asof}",1230,140,BLUE)
    for n,(x,y) in CFG['positions'][kind].items():
        if n not in T:continue
        x,y=82+(x-g['sx'])*.94,194+(y-g['sy'])*.94;v=f'{T[n][2]:.1f}"' if kind=='rain' else str(T[n][2]);st='n62' if len(v)>4 else 'n74'
        text(im,st,v,x,y-19,NAVY,st+'s');text(im,st,v,x,y-19,WHITE);w=width('tag',n.upper())+22;d.rectangle((round(x-w/2),round(y+19),round(x+w/2)-1,round(y+19)+36),fill=NAVY);text(im,'tag',n.upper(),x,y+38,WHITE)
    return im
def main():
    out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
    if not START<=NOW<=END:print('Outside the storm dates in storm.json. Nothing changed.');return
    ap=airports();fresh={s:r for s,r in ap.items() if NOW-r['last']<timedelta(hours=2)}
    if len(fresh)<7:sys.exit(f'Only {len(fresh)} airports have reported in the last 2 hours. Keeping the last pictures.')
    good={s:r for s,r in fresh.items() if not r['nogauge']};rad=radar();fix=corrected(rad,[(r['lat'],r['lon'],r['rain']) for r in good.values()])
    rain,gust,src={},{},[]
    def add(kind,n,a,o,v,w,s):(rain if kind=='rain' else gust)[n]=(a,o,v);src.append(dict(map=kind,town=n,value=v,time=iso(w) if w else None,source=s))
    for s,n in CFG['airports'].items():
        if not n:continue
        if s in good:r=good[s];add('rain',n,r['lat'],r['lon'],r['rain'],r['last'],f'{s} airport gauge')
        if s in ap and ap[s]['gt'] and s not in CFG.get('gust_skip',[]):r=ap[s];add('gust',n,r['lat'],r['lon'],r['gust'],r['gt'],f'{s} airport')
    rep=reports();PORTS[:]=[(n,ap[s]['lat'],ap[s]['lon'],0) for s,n in CFG['airports'].items() if n and s in ap]
    try:storm=[f for f in js(f"https://mesonet.agron.iastate.edu/geojson/lsr.php?sts={START.astimezone(U):%Y-%m-%dT%H:%MZ}&ets={NOW+timedelta(hours=1):%Y-%m-%dT%H:%MZ}&wfos=BOX,OKX,ALY")['features']]
    except Exception as e:storm=[];print('storm reports',repr(e)[:100])
    hidden=[]
    for n,(a,o,v,w,s) in gauges().items():
        est=float(fix(np.array(a),np.array(o)));bad=v<est*.6-.1 or v>est*1.7+.5
        print(f'{n}: {v} at {clock(w)} ({s}); radar and gauges say about {est:.2f}'+(' -> DOES NOT FIT, left off' if bad else ''))
        if bad:hidden.append((n,f'{v} at {clock(w)} does not fit radar and nearby gauges',est))
        else:add('rain',n,a,o,v,w,s)
    for n in CFG.get('rain_gauges',{}):
        if n not in rain and n not in [h[0] for h in hidden]:hidden.append((n,'gauge not reporting',0))
    for n,c in CFG['rain_observers'].items():
        if c.get('unless') in rain:hidden.append((n,f"{c['unless']} has a live gauge in the same spot on the map",0));continue
        # volunteer networks checked by people, not automated home stations, unless storm.json says any_station (checked against radar)
        C=[(v,w,f'{p} observer, {pl}, in an NWS report') for k,pl,v,w,p in rep if k=='rain' and near(pl,c.get('report',n)) and (c.get('any_station') or re.search('cocorahs|co-?op|trained|spotter|asos|public',p,re.I))]
        for f in storm:
            p=f['properties'];o,a=f['geometry']['coordinates'][:2]
            if p['typetext'].upper() in('RAIN','HEAVY RAIN') and p.get('magnitude') and km(a,o,c['lat'],c['lon'])<6.5:C.append((float(p['magnitude']),datetime.fromisoformat(p['valid'].replace('Z','+00:00')),f"{p['source']}, {p['city']}, in an NWS storm report"))
        if c.get('coop'):
            try:
                tot=0;d=START.date()+timedelta(days=1)
                while d<=NOW.astimezone(E).date():
                    q=next((x.get('precip') for x in js(f"https://mesonet.agron.iastate.edu/api/1/daily.json?station={c['coop']}&network=CT_COOP&year={d.year}&month={d.month}")['data'] if x['date']==d.isoformat()),None)
                    if q is None:break
                    tot+=q;C.append((round(tot,2),datetime(d.year,d.month,d.day,8,tzinfo=E),'NWS co-op climate station'));d+=timedelta(days=1)
            except Exception as e:print('co-op',repr(e)[:100])
        est=float(fix(np.array(c['lat']),np.array(c['lon'])));C=[x for x in C if x[0]<=(est*1.5+.5 if c.get('any_station') else est*2.2+.75)] # drops typos
        if not C:hidden.append((n,'no report',est));continue
        v,w,s=max(C,key=lambda x:x[0]);old=v<est*.7-.1
        print(f'{n}: {v} at {clock(w)} ({s}); radar and gauges say about {est:.2f} now'+(' -> OUT OF DATE, left off' if old else ''))
        if old:hidden.append((n,f'{v} at {clock(w)} is out of date',est))
        else:add('rain',n,c['lat'],c['lon'],round(v,2),w,s)
    # higher rain totals from the NWS public reports: a town's number goes up if a report there is higher; a new town goes on if it beats the closest town on the map and has room
    fits=lambda a,o,v:(e:=float(fix(np.array(a),np.array(o))))*.7-.1<=v<=e*1.5+.5
    def drop(kind,have,k,n,v):
        print(kind,f'{k} {have[k][2]} makes room for {n} {v}');hidden.append((k,f'{kind} {have[k][2]}: made room for the higher number in {n}, {v}',0));del have[k];src[:]=[x for x in src if not(x['map']==kind and x['town']==k)]
    rpos=CFG['positions']['rain'];lab=lambda v:f'{v:.1f}"'
    for x in CFG.get('rain_added',[]): # totals checked and added by hand, only for the storm that starts on that date
        if x['storm']==f'{START:%Y-%m-%d}':add('rain',x['town'],x['lat'],x['lon'],x['inches'],datetime.fromisoformat(x['time']),x['source'])
    try:P=sorted(pns('rain',fits),key=lambda x:-x[3])
    except Exception as e:P=[];print('PNS rain',repr(e)[:150])
    for n,a,o,v,w,s in P:
        if n in rain:
            if v>rain[n][2]:
                print(f'{n}: {rain[n][2]} -> {v} ({s})');rain[n]=(*rain[n][:2],v);[x.update(value=v,time=iso(w),source=s) for x in src if x['map']=='rain' and x['town']==n]
            continue
        c=min(rain.values(),key=lambda x:km(a,o,x[0],x[1]))
        if v<=c[2]:continue
        at=rpos.get(n) or px(o,a);xy=room(n,lab(v),*at,[box(k,lab(rain[k][2]),*rpos[k]) for k in rain])
        if not xy and (z:=swap(n,v,*at,rain,rpos,lab,lambda q:math.floor(q*10+.5+1e-6))):xy=z[0];[drop('rain',rain,k,n,v) for k in z[1]]
        if not xy or any(q.upper() not in LET['chars'] for q in n):hidden.append((n,f'rain {v}: no room on the map ({s})',0));continue
        rpos[n]=xy;add('rain',n,a,o,v,w,s)
    hidden[:]=[h for h in hidden if h[0] not in rain or 'gust' in h[1]]
    cap=max(v[2] for v in gust.values())+12
    for n,c in CFG['gust_observers'].items():
        C=[(round(v),w,f'{p}, {pl}, in an NWS report') for k,pl,v,w,p in rep if k=='gust' and near(pl,c.get('report',n)) and v<=cap]
        if C:v,w,s=max(C,key=lambda x:x[0]);add('gust',n,c['lat'],c['lon'],v,w,s)
        else:hidden.append((n,'no gust report',0))
    # more gusts, as long as the labels have room: storm reports first, then local stations from the highest down
    pos=CFG['positions']['gust'];mid=float(np.median([v[2] for v in gust.values()])) if gust else 0
    AIR[:]=[(n,a,o,v) for n,(a,o,v) in gust.items()]
    for kind,f in(('added',added_gusts),('storm',lambda:storm_gusts(storm)),('PNS',lambda:pns('gust')),('local',local_gusts)):
        try:L=sorted(f(),key=lambda x:-x[3])
        except Exception as e:print('extra gusts',kind,repr(e)[:150]);continue
        for n,a,o,v,w,s in L:
            m=next((k for k in gust if k.upper()==n.upper()),None)
            if m:
                if v>gust[m][2] and kind!='local':
                    gust[m]=(*gust[m][:2],v);[x.update(value=v,time=iso(w) if w else None,source=s) for x in src if x['map']=='gust' and x['town']==m]
                continue
            if kind=='local' and v<mid*.75 and n not in CFG.get('gust_keep',[]):hidden.append((n,f'gust {v} looks sheltered next to the airports ({s})',0));continue
            if any(c.upper() not in LET['chars'] for c in n):hidden.append((n,'name cannot be drawn',0));continue
            at=pos.get(n) or px(o,a);xy=room(n,v,*at,[box(k,gust[k][2],*pos[k]) for k in gust])
            if not xy and (z:=swap(n,v,*at,gust,pos,str,int,[] if kind!='local' else [*CFG['airports'].values()])):xy=z[0];[drop('gust',gust,k,n,v) for k in z[1]]
            if not xy:hidden.append((n,f'gust {v}: no room on the map ({s})',0));continue
            pos[n]=xy;add('gust',n,a,o,v,w,s)
    hidden=[h for h in hidden if not(h[1]=='no gust report' and h[0] in gust)]
    if len(rain)<7 or len(gust)<7:sys.exit('Too few towns. Keeping the last pictures.')
    top=max(r['last'] for r in fresh.values());m=sum(v[2] for v in gust.values())/len(gust)
    tenth=lambda v:math.floor(v*10+.5+1e-6)/10 # the map shows tenths, and colors match the number shown; status.json keeps hundredths
    draw('rain',fix,{n:(a,o,tenth(v)) for n,(a,o,v) in rain.items()},clock(top)).save(out/'rain-so-far.jpg',quality=88,subsampling=0);draw('gust',lambda a,o:np.full(np.shape(a),m),gust,clock(top)).save(out/'peak-gusts-so-far.jpg',quality=88,subsampling=0)
    (out/'status.json').write_text(json.dumps(dict(storm=CFG['name'],asof=iso(top),made=iso(NOW),end=iso(END),towns=src,left_off=[dict(town=n,why=y) for n,y,_ in hidden]),indent=1))
    print('AS OF',clock(top));print('rain',{n:v[2] for n,v in rain.items()});print('gust',{n:v[2] for n,v in gust.items()})
if __name__=="__main__":main()
