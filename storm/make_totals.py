"""Rain so far and peak gusts so far for Connecticut, from measurements only. No forecasts.

python storm/make_totals.py OUTFOLDER     (pip install pillow numpy eccodes)
Airports: raw METARs through Iowa State. Observers: NWS reports from Albany and New York, NWS storm reports, NWS co-op station.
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
def near(place,town):
    """'2 SW Newtown', 'Newtown 3.1 NE' or 'Newtown', within 4 miles. Not 'New Canaan' for 'Canaan'."""
    m=re.fullmatch(rf'(?:(\d+) [NSEW]+ )?{town}(?: (\d+(?:\.\d)?) [NSEW]+)?',place,re.I);return bool(m) and float(m[1] or m[2] or 0)<=4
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
    im=Image.open(A/f'frame_{kind}.png').convert('RGB');im.paste(L:=shade(field,[t[:3] for t in T.values()],LET['scales'][kind],*((75,[CFG['positions'][kind][n] for n in T]) if kind=='gust' else ())),(82,194),L);r=Image.open(A/'roads.png').convert('RGBA');im.paste(r,(82,194),r);d=ImageDraw.Draw(im);g=LET['geom']
    text(im,'sub',f"{CFG['name']} • REPORTS AS OF {asof}",1230,140,BLUE)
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
    def add(kind,n,a,o,v,w,s):(rain if kind=='rain' else gust)[n]=(a,o,v);src.append(dict(map=kind,town=n,value=v,time=iso(w),source=s))
    for s,n in CFG['airports'].items():
        if not n:continue
        if s in good:r=good[s];add('rain',n,r['lat'],r['lon'],r['rain'],r['last'],f'{s} airport gauge')
        if s in ap and ap[s]['gt']:r=ap[s];add('gust',n,r['lat'],r['lon'],r['gust'],r['gt'],f'{s} airport')
    rep=reports()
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
    cap=max(v[2] for v in gust.values())+12
    for n,c in CFG['gust_observers'].items():
        C=[(round(v),w,f'{p}, {pl}, in an NWS report') for k,pl,v,w,p in rep if k=='gust' and near(pl,c.get('report',n)) and v<=cap]
        if C:v,w,s=max(C,key=lambda x:x[0]);add('gust',n,c['lat'],c['lon'],v,w,s)
        else:hidden.append((n,'no gust report',0))
    if len(rain)<7 or len(gust)<7:sys.exit('Too few towns. Keeping the last pictures.')
    top=max(r['last'] for r in fresh.values());m=sum(v[2] for v in gust.values())/len(gust)
    tenth=lambda v:math.floor(v*10+.5+1e-6)/10 # the map shows tenths, and colors match the number shown; status.json keeps hundredths
    draw('rain',fix,{n:(a,o,tenth(v)) for n,(a,o,v) in rain.items()},clock(top)).save(out/'rain-so-far.jpg',quality=88,subsampling=0);draw('gust',lambda a,o:np.full(np.shape(a),m),gust,clock(top)).save(out/'peak-gusts-so-far.jpg',quality=88,subsampling=0)
    (out/'status.json').write_text(json.dumps(dict(storm=CFG['name'],asof=iso(top),made=iso(NOW),end=iso(END),towns=src,left_off=[dict(town=n,why=y) for n,y,_ in hidden]),indent=1))
    print('AS OF',clock(top));print('rain',{n:v[2] for n,v in rain.items()});print('gust',{n:v[2] for n,v in gust.items()})
if __name__=="__main__":main()
