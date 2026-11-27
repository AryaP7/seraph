"""Original editorial animation for the SERAPH Observatory concept film.

All particles, links, pulse diagrams and surfaces are illustrative animation.
The two marked research scenes use actual captured SERAPH output.
"""
from pathlib import Path
from functools import lru_cache
import json,math,sys,subprocess
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter,ImageChops,ImageEnhance

R=Path(__file__).resolve().parent
OLD=R.parent/'SERAPH-Cinematic-2026-11-18'
REPO=R.parents[1]
FF='C:/Program Files/ShareX/ffmpeg.exe'
W,H,FPS=1920,1080,24
G=(235,194,105); WHITE=(245,240,226); MUTED=(155,151,138)
names=['ignition','horizon','connections','network','lenses','hawkes','rmt','hamilton','software','evidence','convergence','rupture','reveal','end']
bars=[2,3,2,3,3,2,2,2,2,3,3,1,3,1]
bounds=[0];acc=0
for b in bars:acc+=b;bounds.append(round(acc*240/105*FPS))
scenes=[{'name':n,'start':bounds[i]/FPS,'end':bounds[i+1]/FPS,'frames':bounds[i+1]-bounds[i]} for i,n in enumerate(names)]
DURATION=bounds[-1]/FPS
for p in ('assets','qc','segments'):(R/p).mkdir(exist_ok=True)

@lru_cache(maxsize=90)
def font(size,bold=False,mono=False):
    return ImageFont.truetype('C:/Windows/Fonts/'+('consola.ttf' if mono else 'seguisb.ttf' if bold else 'segoeui.ttf'),size)
def txt(im,xy,s,size=30,color=WHITE,bold=False,mono=False):
    ImageDraw.Draw(im).multiline_text(xy,s,font=font(size,bold,mono),fill=color,spacing=4)
def central(im,y,s,size=80,color=WHITE,bold=True):
    d=ImageDraw.Draw(im);tw=d.textlength(s,font=font(size,bold));txt(im,((W-tw)/2,y),s,size,color,bold)
def ease(v):
    v=np.clip(v,0,1);return float(v*v*(3-2*v))
def clamp(v):return max(0,min(1,float(v)))
def fit(im,w,h):
    k=min(w/im.width,h/im.height);return im.resize((round(im.width*k),round(im.height*k)),Image.Resampling.LANCZOS)
def bg_zoom(src,z,cx=.5,cy=.5):
    sw,sh=src.size;cropw=sw/z;croph=cropw*H/W
    if croph>sh: cropw=sh*W/H;croph=sh
    left=(sw-cropw)*cx;top=(sh-croph)*cy
    return src.transform((W,H),Image.Transform.EXTENT,(left,top,left+cropw,top+croph),Image.Resampling.BICUBIC)
def paste(im,src,x,y):
    if src.mode=='RGBA':im.paste(src,(round(x),round(y)),src)
    else:im.paste(src,(round(x),round(y)))
def glow(base,lines,amount=1):
    haze=lines.resize((W//4,H//4),Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(4)).resize((W,H),Image.Resampling.BILINEAR)
    if amount!=1:haze=ImageEnhance.Brightness(haze).enhance(amount)
    return ImageChops.screen(ImageChops.screen(base,haze),lines)

Y,X=np.mgrid[0:H,0:W]
v=np.exp(-(((X-1220)/900)**2+((Y-530)/570)**2))
back=np.stack([3+v*9,4+v*7,5+v*3],axis=2).astype('uint8')
BACK=Image.fromarray(back)
BLACK=Image.new('RGB',(W,H))
rng=np.random.default_rng(916)
stars=rng.uniform([0,88,.2],[W,990,1],(220,3))
space=rng.normal(0,1,(650,3));space/=np.linalg.norm(space,axis=1)[:,None];space*=rng.uniform(.4,1.7,(650,1))
hero=Image.open(R/'assets/orbital-earth.png').convert('RGB')
globe_capture=fit(Image.open(OLD/'captures/globe-global.jpg').convert('RGB'),1280,720)
screen=fit(Image.open(OLD/'captures/spectrum.jpg').convert('RGB'),1280,720)
evolution=fit(Image.open(OLD/'assets/evolution-vectors-0.png').convert('RGBA'),1650,480)
spectrum=fit(Image.open(OLD/'assets/spectrum-vectors-0.png').convert('RGBA'),1450,470)
shade=np.zeros((H,W,4),dtype=np.uint8);shade[:,:,:3]=0
shade[:,:,3]=(np.clip(1-X/(W*.84),0,1)**1.5*190).astype('uint8')
SHADE=Image.fromarray(shade)

def sparkfield(im,t,scale=1):
    d=ImageDraw.Draw(im)
    for x,y,z in stars:
        xx=(x+t*8*z)%W;yy=y+math.sin(t*.12+x)*2
        val=int((30+90*z)*scale);c=(val,int(val*.8),int(val*.46))
        d.ellipse((xx,yy,xx+1+z,yy+1+z),fill=c)

def frame(im,concept=True,section=''):
    d=ImageDraw.Draw(im);d.rectangle((0,0,W,76),fill='black');d.rectangle((0,1004,W,H),fill='black')
    txt(im,(68,24),'S E R A P H',23,G,True)
    if section:txt(im,(1480,27),section,19,MUTED,mono=True)
    tag='CONCEPT FILM  /  ILLUSTRATIVE ANIMATION' if concept else 'ACTUAL SERAPH  /  CAPTURED 18 NOV 2026'
    txt(im,(68,1030),tag,20,MUTED,mono=True)
    txt(im,(1590,1030),'OBSERVATORY / 01',20,G,mono=True)
    return im

def ring(d,cx,cy,r,t,width=2,color=G,segments=4,skew=1):
    for j in range(segments):
        a=j*360/segments+t*17
        d.arc((cx-r,cy-r*skew,cx+r,cy+r*skew),a,a+360/segments-22,fill=color,width=width)
def iris(im,t,cx=960,cy=540,r=320,energy=1):
    layer=Image.new('RGB',(W,H));d=ImageDraw.Draw(layer)
    for j,rr in enumerate([.25,.42,.58,.78,.89,1,1.16,1.3]):
        col=G if j in (2,5) else (93,77,45)
        ring(d,cx,cy,r*rr,t*(1 if j%2 else -1),2 if j in (2,5) else 1,col,3+j%3)
    for j in range(100):
        a=j*2*math.pi/100+t*.04
        rr=r*1.06;end=rr+(12 if j%5 else 27)
        d.line((cx+math.cos(a)*rr,cy+math.sin(a)*rr,cx+math.cos(a)*end,cy+math.sin(a)*end),fill=(140,114,63),width=1)
    for j in range(12):
        a=j*math.pi/6-t*.15;pts=[]
        for rr,da in [(r*.26,0),(r*.62,.21),(r*.77,.13)]:pts.append((cx+math.cos(a+da)*rr,cy+math.sin(a+da)*rr))
        d.line(pts,fill=(178,140,65),width=2)
    d.ellipse((cx-5,cy-5,cx+5,cy+5),fill=WHITE)
    return glow(im,layer,energy)

raw=(REPO/'seraph/dashboard/assets/globe_geometry.js').read_text(encoding='utf-8')
geometry=json.JSONDecoder().raw_decode(raw[raw.index('{'):])[0]['world']
def xyz(lonlat):
    a=np.asarray(lonlat)*math.pi/180;lon=a[:,0];lat=a[:,1]
    return np.array([np.cos(lat)*np.sin(lon),np.sin(lat),np.cos(lat)*np.cos(lon)]).T
land=[]
for country in geometry:
    for poly in country['r']:
        arr=np.asarray(poly)
        if len(arr)>5:land.append(xyz(arr[::max(1,len(arr)//100)]))
grid=[]
for lat in range(-60,90,30):grid.append(xyz([(lo,lat) for lo in np.linspace(-180,180,145)]))
for lon in range(-180,180,30):grid.append(xyz([(lon,la) for la in np.linspace(-90,90,90)]))
cities=[('NEW YORK',-74,40.7),('LONDON',-.12,51.5),('MUMBAI',72.88,19.08),('SINGAPORE',103.8,1.35),('TOKYO',139.7,35.7),('FRANKFURT',8.68,50.1),('DUBAI',55.3,25.2),('SYDNEY',151.2,-33.9),('HONG KONG',114.17,22.3)]
cp=xyz([(x[1],x[2]) for x in cities])
paths=[]
for i,j in [(0,1),(0,5),(1,2),(1,6),(1,3),(2,3),(2,6),(3,4),(3,7),(4,8),(5,6),(6,8),(2,8)]:
    tt=np.linspace(0,1,70);p=cp[i][None,:]*(1-tt[:,None])+cp[j][None,:]*tt[:,None]
    p/=np.linalg.norm(p,axis=1)[:,None];p*=1+.25*np.sin(tt[:,None]*math.pi);paths.append(p)

def rotate(p,lon,t):
    a=lon*math.pi/180;c=math.cos(a);s=math.sin(a)
    q=p@np.array([[c,0,s],[0,1,0],[-s,0,c]])
    b=.12+math.sin(t*.1)*.05;cb=math.cos(b);sb=math.sin(b)
    return q@np.array([[1,0,0],[0,cb,sb],[0,-sb,cb]])
def project(q,cx,cy,r):return np.column_stack((cx+q[:,0]*r,cy-q[:,1]*r))
def visible_line(d,q,cx,cy,r,col,width=1):
    pp=project(q,cx,cy,r);front=q[:,2]>-.01;cuts=np.where(front[1:]!=front[:-1])[0]+1
    for ix in np.split(np.arange(len(pp)),cuts):
        if len(ix)>1 and front[ix[0]]:d.line([tuple(v) for v in pp[ix]],fill=col,width=width)
def globe(im,t,cx=1190,cy=540,r=390,lon=45,labels=True):
    layer=Image.new('RGB',(W,H));d=ImageDraw.Draw(layer)
    d.ellipse((cx-r,cy-r,cx+r,cy+r),fill=(5,8,9),outline=(170,127,53),width=2)
    for p in grid:visible_line(d,rotate(p,lon,t),cx,cy,r,(33,38,33))
    for p in land:visible_line(d,rotate(p,lon,t),cx,cy,r,(128,106,63),1)
    for j,p in enumerate(paths):
        q=rotate(p,lon,t);visible_line(d,q,cx,cy,r,(177,124,42),1)
        k=int((t*.22+j*.073)%1*(len(q)-1))
        if q[k,2]>.05:
            x,y=project(q[k:k+1],cx,cy,r)[0];d.ellipse((x-3,y-3,x+3,y+3),fill=(255,230,160))
    points=rotate(cp,lon,t)
    for i,q in enumerate(points):
        if q[2]<.12:continue
        x,y=project(q[None,:],cx,cy,r)[0];rr=4+2*math.sin(t*2+i)**2
        d.ellipse((x-rr,y-rr,x+rr,y+rr),fill=WHITE)
        pr=12+(t*12+i*7)%24;d.ellipse((x-pr,y-pr,x+pr,y+pr),outline=(100,75,32),width=1)
        if labels and i in (1,2,3,4):txt(layer,(x+17,y-24),cities[i][0],20,G,mono=True)
    # Inclined orbital instruments; all animated links are conceptual.
    for a in [.35,-.4]:
        u=np.linspace(0,math.pi*2,180);x=np.cos(u)*(r+95);y=np.sin(u)*r*.3
        xx=cx+x*math.cos(a)-y*math.sin(a);yy=cy+x*math.sin(a)+y*math.cos(a)
        d.line(list(zip(xx,yy)),fill=(85,65,31),width=1)
    return glow(im,layer,.95)

def particle_tunnel(im,t,collapse=0):
    layer=Image.new('RGB',(W,H));d=ImageDraw.Draw(layer)
    for j,p in enumerate(space):
        z=(p[2]+2.5-t*.6)%3+.25;k=500/z
        a=j*2.39996+t*.2;target=np.array([math.cos(a),math.sin(a)])*(230+(j%4)*38)
        pos=np.array([960+p[0]*k,540+p[1]*k])*(1-collapse)+(np.array([960,540])+target)*collapse
        x,y=pos
        if 30<x<W-30 and 90<y<990:
            bright=int(55+130*min(1,1/z));col=(bright,int(bright*.8),int(bright*.43))
            old=pos-(pos-np.array([960,540]))*.035*(1-collapse)
            d.line((old[0],old[1],x,y),fill=col,width=2)
    return glow(im,layer,.8)

def surface(im,t):
    lay=Image.new('RGB',(W,H));d=ImageDraw.Draw(lay)
    xx=np.linspace(-1,1,50);zz=np.linspace(-1,1,29)
    pts=[]
    for z in zz:
        h=.32*np.sin(xx*6+z*3-t*1.8)+.20*np.cos(xx*11-z*7+t)
        h+=.55*np.exp(-((xx-.18*math.sin(t))/.45)**2)*math.sin(z*3-t)
        pts.append(np.column_stack((1230+xx*450+z*95,580+z*185-h*145)))
    pts=np.array(pts)
    for j,line in enumerate(pts):d.line([tuple(v) for v in line],fill=(125+int(j/28*105),94+int(j/28*77),46+int(j/28*40)),width=2)
    for j in range(0,50,2):d.line([tuple(v) for v in pts[:,j,:]],fill=(91,78,52),width=1)
    return glow(im,lay,1.3)

def wavefield(im,t,kind):
    lay=Image.new('RGB',(W,H));d=ImageDraw.Draw(lay)
    xx=np.linspace(0,1,440)
    for j in range(15):
        if kind=='hawkes':
            sig=np.zeros_like(xx)
            for loc in [.2,.35,.39,.43,.68,.71,.77]:
                a=(xx-loc+.04*math.sin(t*.8+j*.2));sig+=np.exp(-(a/.008)**2)*np.sin(a*220)*80
            sig+=np.sin(xx*90+t+j)*4
        else:
            amp=(.2+1/(1+np.exp(-(xx-.48)*18)))*58
            sig=(np.sin(xx*37-t*3+j*.22)+.35*np.sin(xx*77+t*2))*amp
        px=720+xx*1050+j*5;py=420+j*19+sig
        col=(int(106+j*8),int(83+j*6),int(38+j*3))
        d.line(list(zip(px,py)),fill=col,width=2 if j in (3,9) else 1)
    return glow(im,lay,1.1)

def title_motion(im,t,lines,size=104,x=100,y=300,color=WHITE,delay=0):
    p=ease((t-delay)/.7)
    if p<=0:return
    lay=Image.new('RGBA',(W,H));txt(lay,(x,y+int(45*(1-p))),lines,size,color,True)
    lay.putalpha(lay.getchannel('A').point(lambda a:round(a*p)))
    im.paste(lay,(0,0),lay)

def render(name,t,dur):
    u=t/dur;im=BACK.copy();sparkfield(im,t)
    if name=='ignition':
        im=iris(im,t,cx=1310,cy=540,r=220+ease(t/3)*100,energy=1.1)
        title_motion(im,t,'EVERY MOVE',100,x=100,y=345,delay=.35)
        title_motion(im,t,'LEAVES A TRACE.',88,x=100,y=465,color=G,delay=1.05)
        txt(im,(104,740),'SYSTEMIC RISK / A NEW PERSPECTIVE',23,MUTED,mono=True)
        im=Image.blend(BLACK,im,ease(t/.65))
    elif name=='horizon':
        im=bg_zoom(hero,1.24-.20*ease(u),.62,.44);im.paste(SHADE,(0,0),SHADE)
        title_motion(im,t,'A WORLD\nIN MOTION.',100,x=100,y=215,delay=.2)
        txt(im,(104,535),'MARKETS. BORDERS. CONNECTIONS.',23,G,mono=True)
        # Slowly orbiting optical marks on the concept artwork.
        lay=Image.new('RGB',(W,H));d=ImageDraw.Draw(lay)
        ring(d,1325,590,420,t,1,(130,103,52),3,.72);im=glow(im,lay,.7)
    elif name=='connections':
        im=particle_tunnel(im,t,.15)
        if t<.35:im=Image.blend(im,Image.new('RGB',(W,H),(230,196,120)),max(0,.28*(1-t/.35)))
        title_motion(im,t,'THE RISK IS IN',96,x=200,y=330,delay=.1)
        title_motion(im,t,'THE CONNECTIONS.',108,x=200,y=447,color=G,delay=.65)
        txt(im,(205,645),'LOOK BEYOND THE INDIVIDUAL SIGNAL',25,MUTED,mono=True)
    elif name=='network':
        im=globe(im,t,lon=35+t*4.8)
        title_motion(im,t,'A NEW\nVANTAGE\nPOINT.',90,x=100,y=260,delay=.1)
        txt(im,(104,700),'FINANCIAL INTELLIGENCE',25,G,mono=True)
        txt(im,(104,752),'AN ORIGINAL CINEMATIC VISION',19,MUTED,mono=True)
    elif name=='lenses':
        central(im,155,'THREE ORIGINAL LENSES.',74)
        layer=Image.new('RGB',(W,H));d=ImageDraw.Draw(layer)
        centers=[(405,530),(960,530),(1515,530)]
        d.line((405,530,1515,530),fill=(85,66,30),width=1)
        for j,(x,y) in enumerate(centers):
            for k in range(4):ring(d,x,y,100+k*28,t*(1 if j%2 else -1)+j,2 if k==1 else 1,G if k==1 else (93,76,46),3)
            d.ellipse((x-4,y-4,x+4,y+4),fill=WHITE)
        im=glow(im,layer,1.2)
        for j,((x,y),label) in enumerate(zip(centers,['HAWKES','RMT','HAMILTON'])):
            w=ImageDraw.Draw(im).textlength(label,font=font(45,True));txt(im,(x-w/2,765),label,45,G,True)
        central(im,870,'ONE RESEARCH SYSTEM',24,MUTED,False)
    elif name in ('hawkes','rmt','hamilton'):
        if name=='rmt':im=surface(im,t)
        else:im=wavefield(im,t,name)
        index={'hawkes':'01','rmt':'02','hamilton':'03'}[name]
        word={'hawkes':'CLUSTERING.','rmt':'STRUCTURE.','hamilton':'REGIMES.'}[name]
        txt(im,(105,223),index+' / '+name.upper(),30,G,mono=True)
        title_motion(im,t,word,76,x=100,y=362,delay=.1)
        copy={'hawkes':'WHEN EVENTS ARRIVE TOGETHER','rmt':'THE SHARED MARKET MODE','hamilton':'CHANGING VOLATILITY STATES'}[name]
        txt(im,(105,492),copy,23,MUTED,mono=True)
        if name=='rmt':txt(im,(105,620),'Σ  →  λ₁  →  ν₁',47,G)
        txt(im,(105,885),'ILLUSTRATIVE MODEL ANIMATION',20,MUTED,mono=True)
    elif name=='software':
        source=globe_capture if t<2.25 else screen
        d=ImageDraw.Draw(im);d.rounded_rectangle((310,163,1610,897),18,fill=(10,11,11),outline=(108,88,48),width=2)
        paste(im,source,320,170)
        txt(im,(100,106),'THE ACTUAL SYSTEM.',38,WHITE,True)
        txt(im,(104,935),'CURRENT INTERFACE / CAPTURED SOFTWARE',22,G,mono=True)
    elif name=='evidence':
        txt(im,(104,155),'OBSERVED STRUCTURE / HISTORICAL RESEARCH',23,G,mono=True)
        title_motion(im,t,'EXPLORE THE EVIDENCE.',78,x=100,y=210,delay=.1)
        txt(im,(105,330),'QUESTION THE SIGNAL.',38,MUTED,True)
        layer=Image.new('RGB',(W,H));d=ImageDraw.Draw(layer)
        d.rounded_rectangle((105,440,1815,890),18,fill=(8,11,12),outline=(96,79,44),width=1)
        im=ImageChops.screen(im,layer);paste(im,evolution,(W-evolution.width)//2,480)
        txt(im,(110,928),'882 SAMPLED WINDOWS  /  2009–2026  /  ACTUAL RESEARCH OUTPUT',22,G,mono=True)
    elif name=='convergence':
        p=ease(u);im=particle_tunnel(im,t,p)
        im=iris(im,t,cx=960,cy=530,r=280+50*p,energy=1.1)
        if t>1:
            central(im,415,'S E R A P H',80,G)
            central(im,545,'STRUCTURE  /  SIGNAL  /  EVIDENCE',21,MUTED,False)
        for x,y,label in [(100,235,'HAWKES'),(1570,235,'RMT'),(100,815,'HAMILTON')]:txt(im,(x,y),label,27,G,mono=True)
    elif name=='rupture':
        # An intentional sound-and-picture vacuum, followed by three brief image cuts.
        if t<.65:im=BLACK.copy()
        elif t<1.2:im=iris(im,t*3,cx=960,cy=540,r=520,energy=1.5)
        elif t<1.7:im=surface(im,t*3)
        else:im=bg_zoom(hero,1.60-.2*u,.73,.55)
    elif name=='reveal':
        im=bg_zoom(hero,1.14-.12*ease(u),.58,.45);im.paste(SHADE,(0,0),SHADE)
        title_motion(im,t,'SERAPH',180,x=100,y=230,delay=.25)
        title_motion(im,t,'SEE THE STRUCTURE.',58,x=110,y=460,color=G,delay=.8)
        title_motion(im,t,'KEEP THE EVIDENCE.',58,x=110,y=537,delay=1.3)
        txt(im,(114,730),'SYSTEMIC RISK RESEARCH',26,WHITE,mono=True)
        d=ImageDraw.Draw(im);end=110+min(1,t/1.2)*740;d.line((110,690,end,690),fill=G,width=2)
        if t<.2:im=Image.blend(im,Image.new('RGB',(W,H),(240,215,150)),.38*(1-t/.2))
    elif name=='end':
        central(im,355,'S E R A P H',105,G)
        central(im,520,'THE OBSERVATORY / CONCEPT FILM',28,WHITE,False)
        central(im,685,'Concept animation · Research prototype · Predictive skill unvalidated.',27,MUTED,False)
        im=Image.blend(BLACK,im,min(ease(t/.3),clamp((dur-t)/.6)))
    im=frame(im,name not in ('software','evidence'),name.upper())
    # Short shutter cuts keep typography separate; no overlapping-page dissolves.
    if name not in ('ignition','rupture','reveal','end'):
        im=Image.blend(BLACK,im,min(1,t/.083,(dur-t)/.083))
    return im

manifest={'title':'SERAPH / THE OBSERVATORY','duration_seconds':DURATION,'resolution':[W,H],'fps':FPS,
          'kind':'Original cinematic concept trailer with actual software inserts',
          'concept_scenes':'AI-generated orbital artwork and original procedural geometry, waves, particles and links are illustrative, not market observations.',
          'actual_scenes':['software','evidence'],'source_capture_date':'2026-11-18','scenes':scenes}
(R/'edit-manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
if '--preview' in sys.argv:
    sheet=Image.new('RGB',(1600,1120));f=font(20)
    for i,s in enumerate(scenes):
        im=render(s['name'],(s['end']-s['start'])*.6,s['end']-s['start'])
        im.save(R/'qc'/f"preview-{s['name']}.jpg",quality=95)
        x=(i%4)*400;y=(i//4)*280;sheet.paste(im.resize((400,225)),(x,y))
        ImageDraw.Draw(sheet).text((x+10,y+233),s['name'].upper(),font=f,fill=G)
    sheet.save(R/'qc/Storyboard.jpg',quality=95);print('Director storyboard ready.');sys.exit()

only=sys.argv[sys.argv.index('--only')+1:] if '--only' in sys.argv else names
for s in scenes:
    name=s['name'];out=R/'segments'/f'{name}.mp4'
    if name not in only:continue
    if '--resume' in sys.argv and out.exists() and out.stat().st_size>1000:continue
    print('Rendering '+name,flush=True)
    with (R/'segments'/f'{name}.log').open('w') as log:
        proc=subprocess.Popen([FF,'-hide_banner','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-an','-c:v','libx264','-preset','fast','-crf','17','-pix_fmt','yuv420p','-threads','6',str(out)],stdin=subprocess.PIPE,stdout=log,stderr=log)
        for f in range(s['frames']):proc.stdin.write(render(name,f/FPS,s['end']-s['start']).tobytes())
        proc.stdin.close()
        if proc.wait():raise RuntimeError(name+' failed')
concat=R/'assets/picture.ffconcat';concat.write_text('ffconcat version 1.0\n'+'\n'.join(f"file '../segments/{s['name']}.mp4'" for s in scenes)+'\n')
with (R/'picture-join.log').open('w') as log:subprocess.run([FF,'-y','-f','concat','-safe','0','-i',str(concat),'-c','copy','-movflags','+faststart',str(R/'SERAPH-Observatory-Picture.mp4')],stdout=log,stderr=log,check=True)
print(f'Picture finished: {DURATION:.3f} seconds',flush=True)
