"""Snow so far for Connecticut, from measured reports only. No forecasts. Same look as the rain map.

python storm/make_snow.py OUTFOLDER     (pip install pillow numpy)
Reports: NWS public reports from Boston, New York and Albany (spotters, CoCoRaHS, co-op, airports) and NWS storm reports.
Every report within the map colors it. Only towns with their own report get a number.
Writes snow-so-far.jpg and snow-status.json (every number with its source and time).
If the reports cannot be reached it stops with an error and the last picture stays up.
"""
import json,re,sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from make_totals import A,BLUE,E,HERE,LET,NAVY,NOW,U,WHITE,clock,geo,iso,js,km,near,shade,text,width
CFG=json.loads((HERE/'snow.json').read_text());START,END=(datetime.fromisoformat(CFG[k]).replace(tzinfo=E) for k in('start','end'))
# her Connecticut Model Center snow colors, so forecast and totals match. The legend is part of assets/frame_snow.png
SCALE=dict(t=[0.1,1,2,3,4,5,6,8,10,12,18,24],c=['#dbdbdb','#bcd2ff','#97d3fb','#50a5f5','#2883f1','#1464d3','#3e0291','#850289','#f51485','#fd5eaf','#dbabd4','#99f7f7'])
# town: lat, lon, label center on the 1920 x 1080 basemap. Most important first: when two labels would touch, the later one is left off
TOWNS={'Hartford':(41.766,-72.673,965,364),'Danbury':(41.395,-73.454,518,580),'New Haven':(41.308,-72.928,885,694),'Bridgeport':(41.18,-73.19,700,826),'Norwich':(41.524,-72.076,1290,578),
 'Norfolk':(41.99,-73.20,655,262),'Windsor Locks':(41.93,-72.63,985,247),'Willimantic':(41.713,-72.217,1180,428),'Groton':(41.33,-72.05,1385,706),'Stamford':(41.053,-73.539,455,905),
 'Waterbury':(41.558,-73.051,745,548),'Middletown':(41.562,-72.651,960,520),'Putnam':(41.915,-71.909,1390,285),'Torrington':(41.80,-73.12,745,390),
 'Storrs':(41.808,-72.249,1190,400),'Litchfield':(41.747,-73.189,672,415),'Meriden':(41.538,-72.807,918,538),'Colchester':(41.575,-72.332,1091,586),'Tolland':(41.872,-72.369,1130,320),
 'Bristol':(41.672,-72.946,820,440),'Thompson':(41.958,-71.863,1372,268),'Greenwich':(41.026,-73.628,398,880),'Newtown':(41.414,-73.304,615,700),'Oxford':(41.434,-73.117,722,600),
 'Ridgefield':(41.281,-73.498,486,734),'Enfield':(41.976,-72.592,1000,247),'Manchester':(41.776,-72.521,1040,370),'Madison':(41.28,-72.60,1010,690),'Old Saybrook':(41.292,-72.376,1130,690),'Warren':(41.743,-73.349,612,386),'Sherman':(41.579,-73.495,512,515)}
NEAR=4*1.609 # a report counts for a town within 4 miles of its center
# ---------- reports: dicts of lat, lon, v, t, src ----------
def lines(t,office):
    """12/21/2026, 0630 AM, CT, Litchfield, 2 NE Litchfield, , , 41.77445, -73.16899, SNOW_24, 0.4, Inch, COCORAHS, 24 hour snowfall,"""
    out=[]
    for l in t.split('\n'):
        q=[z.strip() for z in l.lstrip(':').split(',')];i=next((i for i,z in enumerate(q) if re.fullmatch(r'SNOW(_\d+)?',z)),None)
        if i is None or i<3 or len(q)<i+4 or not q[i+2].lower().startswith('in'):continue
        if re.fullmatch(r'SNOW_\d+',z:=q[i]) and int(z[5:])>24 and START>NOW-timedelta(hours=int(z[5:])):continue # a 48 hour total can hold snow from before this storm
        try:out.append(dict(t=datetime.strptime(q[0]+' '+q[1],'%m/%d/%Y %I%M %p').replace(tzinfo=E),lat=float(q[i-2]),lon=float(q[i-1]),v=float(q[i+1]),place=q[4],src=f'{q[i+3]}, {q[4] or q[3]+" County"} {q[2]}, in an NWS {office} report'))
        except ValueError:continue # trace amounts and broken lines
    return out
def reports():
    out=[];reached=0
    for o in('BOX','OKX','ALY'):
        try:
            L=[x for x in js(f'https://api.weather.gov/products/types/PNS/locations/{o}')['@graph'] if datetime.fromisoformat(x['issuanceTime'])>=START]
            with ThreadPoolExecutor(4) as p:
                for t in p.map(lambda x:js(x['@id'])['productText'],L):out+=lines(t,{'BOX':'Boston','OKX':'New York','ALY':'Albany'}[o])
            reached+=1
        except Exception as e:print(f'::warning::NWS reports {o}',repr(e)[:100])
    try:
        for f in js(f'https://mesonet.agron.iastate.edu/geojson/lsr.php?sts={START.astimezone(U):%Y-%m-%dT%H:%MZ}&ets={NOW+timedelta(hours=1):%Y-%m-%dT%H:%MZ}&wfos=BOX,OKX,ALY')['features']:
            p=f['properties'];o,a=f['geometry']['coordinates'][:2]
            if p['typetext'].upper() in('SNOW','HEAVY SNOW') and p.get('magnitude') not in(None,''):out.append(dict(t=datetime.fromisoformat(p['valid'].replace('Z','+00:00')),lat=a,lon=o,v=float(p['magnitude']),place=p['city'],src=f"{p['source']}, {p['city']}, in an NWS storm report"))
    except Exception as e:print('::warning::storm reports',repr(e)[:100])
    if reached<2:sys.exit('NWS reports not reached. Keeping the last picture.')
    return out
def observers(get=js):
    def js(u):
        for i in range(3):
            try:return get(u)
            except Exception:
                if i==2:raise

    """CoCoRaHS and co-op observers for the mornings in "observers" in snow.json, zeros included, so color does not spread where no snow fell. A trace counts as zero."""
    out=[]
    for net in('CT_COCORAHS','CT_COOP','NY_COCORAHS','MA_COCORAHS','RI_COCORAHS'):
        if not CFG.get('observers'):break
        P={f['properties']['sid']:(f['properties']['sname'],f['geometry']['coordinates']) for f in js(f'https://mesonet.agron.iastate.edu/geojson/network/{net}.geojson')['features']}
        for day in CFG['observers']:
            for x in js(f'https://mesonet.agron.iastate.edu/api/1/daily.json?network={net}&date={day}')['data']:
                if x.get('snow') is None or x['station'] not in P:continue
                n,(o,a)=P[x['station']];v=float(x['snow']);out.append(dict(t=datetime.fromisoformat(day+'T07:00').replace(tzinfo=E),lat=a,lon=o,v=v if v>=.1 else 0.,place=n,src=f"{'CoCoRaHS' if 'COCO' in net else 'NWS co-op'} observer, {n}"))
    return out
def clean(R,start,now):
    """storm reports on or near the map, one per spot (the highest: a storm total never goes down), without typos and out of date numbers"""
    R=[r for r in R if start<r['t']<=now+timedelta(minutes=10) and 40.6<r['lat']<42.7 and -74.6<r['lon']<-71 and 0<=r['v']<60];best={}
    for r in sorted(R,key=lambda r:(r['v'],r['t'])):best[round(r['lat'],2),round(r['lon'],2)]=r
    R=list(best.values());keep=[];off=[]
    for r in R:
        N=sorted((km(r['lat'],r['lon'],q['lat'],q['lon']),i) for i,q in enumerate(R) if q is not r);N=[R[i] for d,i in N if d<35]
        m=sorted(q['v'] for q in N[:7]);m=m[len(m)//2] if len(m)>=3 else None
        new=[q['v'] for q in N[:12] if q['t']-r['t']>timedelta(hours=3)];new=sorted(new)[len(new)//2] if len(new)>=2 else None
        if m is not None and r['v']>m*2.5+3:off.append((r,f'far above nearby reports, about {m}'))
        elif new is not None and r['v']<new*.7-.3:off.append((r,f'out of date, newer reports nearby are about {new}'))
        elif r['v']<.1 and len(Q:=sorted(q['v'] for q in N[:5]))>=3 and Q[len(Q)//2]>=.3:off.append((r,f'zero, but nearby reports are about {Q[len(Q)//2]}'))
        else:keep.append(r)
    return keep,off
def field(R):
    """a blend of every report, weighted to the closest"""
    def f(a,o):
        s=w=0
        for r in R:q=1/((((a-r['lat'])**2+((o-r['lon'])*.75)**2)/.004+.3)**1.5);s=s+q*r['v'];w=w+q
        return s/w
    return f
def pick(R):
    """each town's report: the highest within 4 miles that is not closer to another town here, then only towns whose labels do not touch"""
    T={};boxes=[];home=lambda r:min(TOWNS,key=lambda n:km(*TOWNS[n][:2],r['lat'],r['lon']))
    for n,(a,o,x,y) in TOWNS.items():
        C=[r for r in R if km(a,o,r['lat'],r['lon'])<=NEAR and home(r)==n]
        if not C:continue
        own=[r for r in C if near(r['place'],n) or 'Official NWS' in r['src']];C=own if own and max(r['v'] for r in own)>=.85*max(r['v'] for r in C) else C # its own report before a neighbor's
        w=max(width('tag',n.upper())+22,150)/.94/2;b=(x-w-4,y-51,x+w+4,y+62)
        if any(b[0]<c[2] and c[0]<b[2] and b[1]<c[3] and c[1]<b[3] for c in boxes):continue
        boxes.append(b);T[n]=max(C,key=lambda r:(r['v'],r['t']))
    return T
def inside(o,a,rings):
    c=False
    for g in rings:
        for (x1,y1),(x2,y2) in zip(g,g[1:]+g[:1]):
            if (y1>a)!=(y2>a) and o<(x2-x1)*(a-y1)/(y2-y1)+x1:c=not c
    return c
def pick_highest(R):
    """the highest report in each town, by the town's real borders, biggest totals placed first. New towns get their label at the report itself"""
    FIX={k.upper():v for k,v in CFG.get('set',{}).items()}
    G=json.loads((HERE.parent/'damage/assets/town_lines.json').read_text());K={n.upper():n for n in TOWNS};B={};T={};boxes=[]
    M=np.array([[a,o,1] for a,o,_,_ in TOWNS.values()]);fx,fy=(np.linalg.lstsq(M,np.array([v[i] for v in TOWNS.values()]),rcond=None)[0] for i in(2,3))
    g=LET['geom'];shields=[((x-82)/.94+g['sx']-40,(y-194)/.94+g['sy']-38,(x-82)/.94+g['sx']+40,(y-194)/.94+g['sy']+38) for x,y in((877,475),(1053,705),(1208,513),(303,765),(1138,250))]
    for r in R:
        n=next((n for n,g in G.items() if inside(r['lon'],r['lat'],g)),None)
        if n and n in FIX:r['v']=min(r['v'],FIX[n]);r['src']+=', set by Rachel' # changes the color too
        if n and (n not in B or r['v']>B[n]['v']):B[n]=r
    for n,r in sorted(B.items(),key=lambda q:(q[0] not in FIX,-q[1]['v'])):
        k=K.get(n,n.title())
        if k not in TOWNS:p=np.array([r['lat'],r['lon'],1]);TOWNS[k]=(r['lat'],r['lon'],int(p@fx),int(p@fy))
        X,Y=TOWNS[k][2:];w=max(width('tag',n)+22,150)/.94/2;hit=lambda b,L:any(b[0]<c[2] and c[0]<b[2] and b[1]<c[3] and c[1]<b[3] for c in L)
        spots=sorted(((dx,dy) for dx in range(-36,37,6) for dy in range(-36,37,6)),key=lambda d:d[0]**2+d[1]**2) # a label may move a little to fit, and never covers a highway shield
        m=next((d for d in spots if not hit((X+d[0]-w-4,Y+d[1]-51,X+d[0]+w+4,Y+d[1]+62),boxes+shields)),None)
        if not m:print('no room:',k,r['v']);continue
        x,y=X+m[0],Y+m[1];b=(x-w-4,y-51,x+w+4,y+62);TOWNS[k]=(*TOWNS[k][:2],x,y)
        boxes.append(b);T[k]=r
    return T
def inches(v):return f'{v:.1f}'.removesuffix('.0')+'"'
def steer(T):
    """color points: a patch under each number and name, so the color there matches the number"""
    out=[]
    for n,r in T.items():
        x,y=TOWNS[n][2:]
        for i in(-60,0,60):
            for j in(-30,10,45):lo,la=geo(np.array(float(x+i)),np.array(float(y+j)));out.append((float(la),float(lo),r['v']+(.25 if r['v'] in SCALE['t'] else 0))) # an even 2 sits on the edge of the 2 inch color, so lean into it
    return out
def draw(T,R,sub):
    im=Image.open(A/('frame_snow_final.png' if CFG.get('final') else 'frame_snow.png')).convert('RGB');g=LET['geom']
    Z=[dict(r,v=-.6) for r in R if r['v']<.1] if CFG.get('observers') else [] # with zeros in hand, color stops where no snow fell
    if T:L=shade(field([r for r in R if r['v']>=.1 or not Z]+Z),steer(T)+[(r['lat'],r['lon'],r['v']) for r in (Z+[r for r in R if r['v']>=.1] if Z else [])],SCALE);im.paste(L,(82,194),L);r=Image.open(A/'roads.png').convert('RGBA');im.paste(r,(82,194),r)
    text(im,'sub',sub,1230,140,BLUE);d=ImageDraw.Draw(im)
    for n,r in T.items():
        x,y=TOWNS[n][2:];x,y=82+(x-g['sx'])*.94,194+(y-g['sy'])*.94;v=inches(r['v']);st='n62' if len(v)>4 else 'n74'
        text(im,st,v,x,y-19,NAVY,st+'s');text(im,st,v,x,y-19,WHITE);w=width('tag',n.upper())+22;d.rectangle((round(x-w/2),round(y+19),round(x+w/2)-1,round(y+19)+36),fill=NAVY);text(im,'tag',n.upper(),x,y+38,WHITE)
    return im
def main():
    out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
    if not START<=NOW<=END:print('Outside the storm dates in snow.json. Nothing changed.');return
    R,off=clean(reports()+observers(),START,NOW);T=(pick_highest if CFG.get('labels')=='highest' else pick)([r for r in R if r['v']>=.1]) # zeros color the map but never take a label spot
    for r,why in off:print('left off:',r['v'],clock(r['t']),r['src'],'-',why)
    if len(T)<3:
        old=HERE/'snow-status.json';old=json.loads(old.read_text()) if old.exists() else {}
        if old.get('start')==iso(START) and old.get('towns'):sys.exit(f'Only {len(T)} towns. Keeping the last picture.')
        T,sub={},f"{CFG['name']} • WAITING FOR REPORTS" # so the last storm's numbers never show under a new storm
    else:sub=f"{CFG['name']} • REPORTS {'THROUGH' if CFG.get('final') else 'AS OF'} {clock(max(r['t'] for r in R))}"
    draw(T,R,sub).save(out/'snow-so-far.jpg',quality=88,subsampling=0)
    (out/'snow-status.json').write_text(json.dumps(dict(storm=CFG['name'],start=iso(START),end=iso(END),made=iso(NOW),towns=[dict(town=n,value=r['v'],time=iso(r['t']),source=r['src']) for n,r in T.items()],reports=len(R),left_off=[dict(value=r['v'],time=iso(r['t']),source=r['src'],why=y) for r,y in off]),indent=1))
    print(sub);print({n:r['v'] for n,r in T.items()})
if __name__=='__main__':main()
