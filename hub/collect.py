#!/usr/bin/env python3
"""River Flood Hub collector. Usage: python3 collect.py DIR
DIR holds geo.json and, when there is one, the previous data.json. Writes DIR/data.json.
Prints one line per NEW alert, or NO NEW ALERTS. Needs: pip install eccodes numpy
Sources: USGS water services, NOAA NWPS, NWS alerts, NOAA MRMS/FLASH CREST."""
import sys,os,json,re,gzip,base64,time,urllib.request as U
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor as TP
D=sys.argv[1];ET=ZoneInfo('America/New_York');NOW=int(time.time())
CREST=[1.5,2.0,3.0]           # quiet days sit near 1.2 in a few tiny brooks. m3/s/km2: keep an eye on it, concerning, serious
CF=91.47                      # to cfs per square mile
CAT={'minor':1,'moderate':2,'major':3};CN=['no','minor','moderate','major']
errs=[];NAMES={'YTCC3':'Yantic River in Norwich'};IDS={'QPCC3':'01195490','RIPC3':'01209901'}   # NOAA lists these two without the right USGS number
def get(u,raw=False,n=3):
    for i in range(n):
        try:
            b=U.urlopen(U.Request(u,headers={'User-Agent':'CT River Flood Hub'}),timeout=45).read()
            return b if raw else json.loads(b)
        except Exception as e:
            if i==n-1: raise
            time.sleep(2+3*i)
def ts(s): return int(datetime.fromisoformat(s.replace('Z','+00:00')).timestamp())
def when(t): return datetime.fromtimestamp(t,ET).strftime('%-I %p %A') if t%3600==0 else datetime.fromtimestamp(t,ET).strftime('%-I:%M %p %A')
def cat(v,th): return max([0]+[CAT[k] for k in CAT if th.get(k) is not None and v>=th[k]])
try: old=json.load(open(D+'/data.json'))
except Exception: old={}
state=old.get('state',{'riv':{},'nws':{},'crest':{}});first=not old
new=[]
def alert(kind,lev,text): new.append({'t':NOW,'k':kind,'l':lev,'x':text})

# ---------- USGS: every stream gauge in Connecticut, last 2 days ----------
usgs={}
try:
    j=get('https://waterservices.usgs.gov/nwis/iv/?format=json&stateCd=ct&parameterCd=00065,00060&siteType=ST&siteStatus=active&period=P2D')
    for s in j['value']['timeSeries']:
        si=s['sourceInfo'];no=si['siteCode'][0]['value'];p=s['variable']['variableCode'][0]['value']
        ty=[x['value'] for x in si.get('siteProperty',[]) if x['name']=='siteTypeCd']
        v=[[ts(x['dateTime']),float(x['value'])] for b in s['values'][:1] for x in b['value'] if float(x['value'])>-900]
        if not v or 'ST-TS' in ty: continue
        g=si['geoLocation']['geogLocation']
        o=usgs.setdefault(no,{'name':si['siteName'],'lat':g['latitude'],'lon':g['longitude']})
        o['stage' if p=='00065' else 'flow']=v
except Exception as e: errs.append('USGS river gauges');print('USGS failed:',e,file=sys.stderr)

# ---------- NWPS: official flood stages and river forecasts ----------
rivers=[]
def one(g):
    L=g['lid'];d=get('https://api.water.noaa.gov/nwps/v1/gauges/'+L);c=d.get('flood',{}).get('categories',{})
    th={k:(c.get(k) or {}).get('stage') for k in ('action','minor','moderate','major')};th={k:v for k,v in th.items() if v is not None and v>-900}
    if 'minor' not in th: return None
    sf=get(f'https://api.water.noaa.gov/nwps/v1/gauges/{L}/stageflow')
    pts=lambda k:[[ts(x['validTime']),round(x['primary'],2)] for x in (sf.get(k) or {}).get('data') or [] if x['primary']>-900]
    ob=[p for p in pts('observed') if p[0]>NOW-172800];no=IDS.get(L) or d.get('usgsId') or '';u=usgs.get(no,{});same=0
    us=u.get('stage') or []
    if us:
        if not ob: ob=us
        else:
            m=dict(us);dif=[abs(m[t]-v) for t,v in ob[-12:] if t in m]
            same=int(bool(dif) and max(dif)<.15)
            if same: ob+=[p for p in us if p[0]>ob[-1][0]]
    if not ob or NOW-ob[-1][0]>6*3600: return None
    t,v=ob[-1];pv=min(ob,key=lambda p:abs(p[0]-(t-10800)))[1]
    f=[p for p in pts('forecast') if p[0]>t] if g['status']['forecast']['floodCategory']!='fcst_not_current' else []
    r={'id':L,'usgs':no,'same':same,'name':NAMES.get(L,d['name']),'lat':d['latitude'],'lon':d['longitude'],'th':th,'t':t,'v':round(v,2),'c':cat(v,th),'d3':round(v-pv,2)}
    fl=(u.get('flow') or [])
    if fl: r['q']=round(fl[-1][1])
    step=1800;keep={};[keep.__setitem__(p[0]//step,p) for p in ob];r['ob']=[[a,round(b,2)] for a,b in sorted(keep.values())]
    if f:
        pk=max(f,key=lambda p:p[1]);r['fc']=f
        r['pk']={'t':pk[0],'v':pk[1],'c':cat(pk[1],th),'up':pk[0]==f[-1][0] and pk[1]>v,'fs':next((p[0] for p in f if p[1]>=th['minor']),None)}
        r['iss']=ts(sf['forecast']['issuedTime']) if sf['forecast'].get('issuedTime') else None
    return r
try:
    G=get('https://api.water.noaa.gov/nwps/v1/gauges?bbox.xmin=-73.75&bbox.ymin=40.95&bbox.xmax=-71.75&bbox.ymax=42.1&srid=EPSG_4326')['gauges']
    G=[g for g in G if g['state']['abbreviation']=='CT' and not re.search(r'Sound|Lake|Reservoir|Great Creek',g['name']) and g['status']['observed']['floodCategory']!='obs_not_current']
    def safe(g):
        try: return one(g)
        except Exception as e: print('gauge',g['lid'],e,file=sys.stderr);return next((dict(x,old=1) for x in old.get('rivers',[]) if x['id']==g['lid']),None)
    with TP(6) as ex: rivers=[r for r in ex.map(safe,G) if r]
except Exception as e: errs.append('NWS river forecasts');rivers=old.get('rivers',[]);print('NWPS failed:',e,file=sys.stderr)
rivers.sort(key=lambda r:(-max(r['c'],r.get('pk',{}).get('c',0)),-r['c'],-max(r['v'],r.get('pk',{}).get('v',0))/r['th']['minor']))
for r in rivers:
    if r.get('old'): continue
    s=state['riv'].setdefault(r['id'],{'o':0,'f':0,'z':0});p=r.get('pk')
    if r['c']==0 and (not p or p['c']==0):
        s['z']=s['z'] or NOW
        if NOW-s['z']>43200: s['o']=s['f']=0
    else: s['z']=0
    if r['c']>s['o']:
        alert('river',r['c'],f"{r['name']} is in {CN[r['c']]} flooding now: {r['v']:.1f} ft at {when(r['t'])}. Flood stage is {r['th']['minor']:g} ft."+(f" NWS forecast high: {p['v']:.1f} ft around {when(p['t'])}." if p and p['v']>r['v'] else ''));s['o']=r['c'];s['f']=max(s['f'],r['c'])
    if p and p['c']>s['f']:
        alert('forecast',p['c'],f"{r['name']} is forecast to reach {CN[p['c']]} flooding: {p['v']:.1f} ft around {when(p['t'])}"+(', and still rising when the forecast ends' if p['up'] else '')+f". It is {r['v']:.1f} ft now and flood stage is {r['th']['minor']:g} ft.");s['f']=p['c']
have={r['usgs'] for r in rivers}|{'01195490','01209901'};other=[]   # these two are Southington and Stamford, already in rivers
try: PK=json.load(open(D+'/geo.json'))['peaks']   # yearly peak flows since 1986 from USGS: y median, x top 10%, m highest, n years
except Exception: PK={}
hi=state.setdefault('hi',{});HN=['','high water','very high water','its highest flow since 1986']
for no,u in usgs.items():
    if no in have or not u.get('stage'): continue
    t,v=u['stage'][-1]
    if NOW-t>6*3600: continue
    pv=min(u['stage'],key=lambda p:abs(p[0]-(t-10800)))[1]
    n=re.sub(r',?\s*(CT|CONN)\.?$','',u['name'].strip(),flags=re.I).title().replace("'S","'s")
    for a,b in ((' At ',' at '),(' Near ',' near '),(' Nr ',' near '),(' Abv ',' above '),(' Above ',' above '),(' Below ',' below '),(' Blw ',' below '),(' In ',' in '),(' R ',' River '),(' Bk ',' Brook ')): n=n.replace(a,b)
    o={'id':no,'name':n,'lat':u['lat'],'lon':u['lon'],'t':t,'v':round(v,2),'d3':round(v-pv,2)}
    if u.get('flow'): o['q']=round(u['flow'][-1][1])
    if no in PK and o.get('q') is not None:
        k=PK[no];o['p']=round(100*o['q']/k['y']);o['h']=3 if o['q']>=k['m'] else 2 if o['q']>=k['x'] else 1 if o['q']>=k['y'] else 0
        s=hi.setdefault(no,[0,0])
        if o['h']==0:
            s[1]=s[1] or NOW
            if NOW-s[1]>43200: s[0]=0
        else: s[1]=0
        if o['h']>s[0]:
            alert('high',o['h']-1,f"{n} is at {HN[o['h']]}: {o['q']:,} cubic feet per second, {o['p']}% of its typical yearly high, at {when(t)}. It has no official flood stage, so this is not an NWS flood category.");s[0]=o['h']
    other.append(o)
other.sort(key=lambda o:-o.get('p',-1))
if 'USGS river gauges' in errs: other=old.get('other',[])

# ---------- NWS flood alerts touching Connecticut ----------
nws=[]
try:
    for f in get('https://api.weather.gov/alerts/active?area=CT')['features']:
        p=f['properties'];e=p['event']
        if 'Flood' not in e or p.get('messageType')=='Cancel': continue
        ar=[a.strip() for a in p['areaDesc'].split(';')];ug=p['geocode'].get('UGC',[])
        ar=[a for a,g in zip(ar,ug) if g[:2]=='CT'] if len(ar)==len(ug) else ar
        if not ar: continue
        vt=(p['parameters'].get('VTEC') or [''])[0].strip('/').split('.');key='.'.join(vt[2:6]) if len(vt)>5 else f['id']
        ds=re.sub(r'\s+',' ',p['description'] or '')
        m=re.search(r'WHAT\W+(.*?)(?=\* W|$)',ds);wh=m.group(1).strip() if m else ds[:260]
        m=re.search(r'\* WHERE\W+(.*?)(?=\* W|\* [A-Z]{4}|$)',ds);rv=m.group(1).strip(' .')[:90] if m else ''
        nws.append({'k':key,'e':e,'a':[a.replace(', CT','') for a in ar],'r':rv if e=='Flood Warning' and re.search('River|Brook',rv) else None,'w':wh[:400],'on':ts(p['onset'] or p['effective']),'end':ts(p['ends'] or p['expires'])})
    rank=lambda e:next((i for i,x in enumerate(('Flash Flood Warning','Flood Warning','Coastal Flood Warning','Flood Advisory','Flood Watch')) if e==x),9)
    nws.sort(key=lambda a:(rank(a['e']),a['on']))
    for a in nws:
        if a['k'] not in state['nws'] and not a['e'].startswith('Coastal'):
            alert('nws',3 if 'Flash' in a['e'] and 'Warning' in a['e'] else 1,f"{a['e']}: "+(a['r']+'. ' if a['r'] else '')+f"{', '.join(a['a'][:6])}{' and more' if len(a['a'])>6 else ''}, until {when(a['end'])}.")
        state['nws'][a['k']]=a['end']
    state['nws']={k:v for k,v in state['nws'].items() if v>NOW-172800}
except Exception as e: errs.append('NWS alerts');nws=[a for a in old.get('nws',[]) if a['end']>NOW];print('alerts failed:',e,file=sys.stderr)

# ---------- MRMS FLASH: CREST maximum unit streamflow ----------
crest=old.get('crest')
try:
    import numpy as np,eccodes as ec
    B='https://mrms.ncep.noaa.gov/2D/FLASH/CREST_MAXUNITSTREAMFLOW/'
    fs=sorted(set(re.findall(r'href="(MRMS_FLASH_CREST_MAXUNITSTREAMFLOW_00\.00_(\d{8}-\d{6})\.grib2\.gz)"',get(B,True).decode())))
    tm=lambda s:int(datetime.strptime(s,'%Y%m%d-%H%M%S').replace(tzinfo=timezone.utc).timestamp())
    fs=[(a,tm(b)) for a,b in fs];hist=(crest or {}).get('hist',[]);last=hist[-1][0] if hist else 0
    todo=[f for f in fs if f[1]>max(last,NOW-86400)]
    recent=[f for f in fs if f[1]>(max(min(last,fs[-1][1]-3600),fs[-1][1]-10800) if last else fs[-1][1]-3600)];older=[f for f in todo if f not in recent and f[1]%3600==0]
    geo=json.load(open(D+'/geo.json'));g=geo['grid'];W,H=g['w'],g['h']
    tid=np.frombuffer(base64.b64decode(g['b']),np.uint8).reshape(H,W)
    def grid(f):
        h=ec.codes_new_from_message(gzip.decompress(get(B+f[0],True)));ni=ec.codes_get(h,'Ni');v=ec.codes_get_values(h).reshape(-1,ni);ec.codes_release(h)
        i=round((g['x0']+360-230.005)/.01);k=round((54.995-g['y0'])/.01);return np.maximum(v[k:k+H,i:i+W],0)
    peak=np.zeros((H,W));A=None;land=tid>0
    for f in sorted(older+recent,key=lambda f:f[1]):
        A=grid(f);valid=f[1];hist.append([f[1],round(float(A[land].max()),2)])
        if f in recent: peak=np.maximum(peak,A)
    lev=lambda a:max([0]+[i+1 for i,c in enumerate(CREST) if (a>=c).sum()>=2])   # two or more 1-km cells, so one stray cell never counts
    tw=[]
    for i,n in enumerate(geo['names']):
        a=peak[tid==i+1]
        if a.size: tw.append({'n':n,'m':round(float(a.max()),2),'l':lev(a)})
    tw.sort(key=lambda t:(-t['l'],-t['m']))
    hist=sorted({h[0]:h for h in hist if h[0]>NOW-86400}.values())
    crest={'t':valid,'max':round(float(A[land].max()),2),'pk':round(float(peak[land].max()),2),'l':tw[0]['l'],'towns':tw[:15],'n':[sum(t['l']>=k for t in tw) for k in (1,2,3)],'hist':hist,'g':base64.b64encode(np.minimum(np.round(A*20),255).astype(np.uint8).tobytes()).decode()}
    st={k:v for k,v in state['crest'].items() if v[1]>NOW-21600};hot=[t for t in tw if t['l']>=2 and t['l']>st.get(t['n'],[0])[0]]
    if hot:
        L=hot[0]['l'];alert('crest',L,f"CREST unit streamflow is {'serious' if L==3 else 'concerning'} in {', '.join(t['n'] for t in hot[:8])}{' and more' if len(hot)>8 else ''}. Peak {hot[0]['m']:.1f} m³/s/km² (about {hot[0]['m']*CF:.0f} cfs/mi²) in {hot[0]['n']}. Flash flooding is possible there.")
    for t in tw:
        if t['l']>=2: st[t['n']]=[max(t['l'],st.get(t['n'],[0])[0]),NOW]
    state['crest']=st
except Exception as e: errs.append('CREST streamflow');print('CREST failed:',repr(e),file=sys.stderr)

log=(new+old.get('log',[]))[:60]
json.dump({'made':NOW,'errs':errs,'rivers':rivers,'other':other,'nws':nws,'crest':crest,'lim':CREST,'log':log,'state':state},open(D+'/data.json','w'),separators=(',',':'),ensure_ascii=False)
print(f"{len(rivers)} gauges with flood stages, {len(other)} other gauges, {len(nws)} NWS flood alerts, CREST max {crest and crest['max']}. Failed: {errs or 'none'}")
if new: print('NEW ALERTS:');[print('-',a['x']) for a in new]
else: print('NO NEW ALERTS')
