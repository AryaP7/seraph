"""Cinematic edit of fresh SERAPH captures. Media output only."""
from pathlib import Path
from functools import lru_cache
import json,math,subprocess,sys
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter,ImageEnhance
R=Path(__file__).resolve().parent
FF='C:/Program Files/ShareX/ffmpeg.exe'
W,H,FPS=1920,1080,30
G='#e3c76a'; WHITE='#f4f0e7'; M='#b6b0a4'; BG='#050606'
names=['hook','brand','globe','graph','history','pillars','spectrum','evolution','correlation','hamilton','warning','evidence','montage','outro']
bars=[1.5,1.5,4,3,3.5,2.5,3,3,3,2.5,3,2,1,2.5]
bounds=[0]; acc=0
for b in bars:acc+=b;bounds.append(round(acc*240/105*FPS))
scenes=[{'name':n,'start':bounds[i]/FPS,'end':bounds[i+1]/FPS,'frames':bounds[i+1]-bounds[i]} for i,n in enumerate(names)]
total=bounds[-1]/FPS
for d in ('plates','segments','qc'):(R/d).mkdir(exist_ok=True)
@lru_cache(maxsize=80)
def font(size,bold=False,mono=False):return ImageFont.truetype('C:/Windows/Fonts/'+('consola.ttf' if mono else 'seguisb.ttf' if bold else 'segoeui.ttf'),size)
def text(im,xy,s,size=30,c=WHITE,bold=False,mono=False):ImageDraw.Draw(im).multiline_text(xy,s,font=font(size,bold,mono),fill=c,spacing=12)
def center(im,y,s,size=60,c=WHITE,bold=True):
    d=ImageDraw.Draw(im);w=d.textlength(s,font=font(size,bold));text(im,((W-w)/2,y),s,size,c,bold)
def wrap(im,xy,s,width,size=30,c=M):
    d=ImageDraw.Draw(im);lines=[];line=''
    for word in s.split():
        test=(line+' '+word).strip()
        if d.textlength(test,font=font(size))>width and line:lines.append(line);line=word
        else:line=test
    if line:lines.append(line)
    text(im,xy,'\n'.join(lines),size,c)
def fit(source,size):
    k=min(size[0]/source.width,size[1]/source.height)
    return source.resize((round(source.width*k),round(source.height*k)),Image.Resampling.LANCZOS)
def load(path,crop=None,grade=False):
    im=Image.open(R/path).convert('RGBA')
    if crop:im=im.crop(crop)
    if grade:
        rgb=ImageEnhance.Brightness(im.convert('RGB')).enhance(1.12)
        im=rgb.convert('RGBA')
    return im
def paste(im,source,box):
    x,y,w,h=box;img=fit(source,(w,h));im.alpha_composite(img,(round(x+(w-img.width)/2),round(y+(h-img.height)/2)))
def card(im,box):ImageDraw.Draw(im).rounded_rectangle(box,22,fill=(13,14,14,255),outline=(71,62,42,255),width=1)
def svg(n):return load('assets/'+n+'-vectors-0.png')
# A restrained editorial light field, separate from every scientific plot.
yy,xx=np.mgrid[0:H,0:W]
rad=np.exp(-(((xx-1440)/870)**2+((yy-450)/660)**2))*1.0
back=np.zeros((H,W,4),np.uint8);back[:,:,0]=5+rad*13;back[:,:,1]=6+rad*9;back[:,:,2]=6+rad*3;back[:,:,3]=255
BACK=Image.fromarray(back,'RGBA')
particles=[(float((i*357.43)%W),float((i*171.71)%H),float(.1+(i%9)*.06)) for i in range(65)]
def base(chapter='',status='',note=''):
    im=BACK.copy();d=ImageDraw.Draw(im)
    d.line((80,104,1840,104),fill='#403724',width=1)
    text(im,(80,42),'S E R A P H',27,G,True)
    text(im,(480,47),chapter,20,M,mono=True)
    tw=d.textlength(status,font=font(19,mono=True));text(im,(1840-tw,48),status,19,G,mono=True)
    if note:
        d.line((80,968,1840,968),fill='#403724',width=1)
        text(im,(80,994),note,24,M)
    return im
def title(im,kicker,heading,sub=None):
    text(im,(84,150),kicker,23,G,mono=True)
    text(im,(80,202),heading,66,WHITE,True)
    if sub:text(im,(83,300),sub,29,M)

plates={}; foregrounds={}
im=base('A SYSTEMIC RISK RESEARCH INTERFACE','ACTUAL UI / FRESH CAPTURES')
plates['hook']=im
plates['brand']=BACK.copy()
im=base('01 / GLOBAL CONTEXT','SOURCE GEOGRAPHY','Source locations and evidence links; geographic colour is not measured market risk.')
text(im,(80,202),'The world.\nIn context.',78,WHITE,True)
wrap(im,(84,438),'Sources. Locations. Coverage.',420,34)
text(im,(84,734),'EXPLORE THE\nSOURCE RECORD',25,G,mono=True)
plates['globe']=im

im=base('02 / INTELLIGENCE GRAPH','DOCUMENTED RELATIONSHIPS','Edges record source and registry relationships. They do not establish causal market impact.')
text(im,(80,178),'Follow the\nconnections.',72,WHITE,True)
wrap(im,(84,410),'Events → entities → sources.',490,32)
text(im,(84,725),'85 NODES',47,G,True);text(im,(84,798),'226 EVIDENCE LINKS',24,M,mono=True)
plates['graph']=im
foregrounds['graph']=load('captures/intelligence-source-close.jpg',(285,88,934,704),True)

im=base('03 / HISTORICAL REPLAY','30 APR 2020 / PARTIAL COVERAGE','CSRS is a contemporaneous risk-state score, not a probability of a future market loss.')
title(im,'REPLAY THE RECORD','See the state. Keep the context.')
card(im,(80,354,660,920));card(im,(690,354,1840,920))
text(im,(112,379),'COMPOSITE SYSTEMIC RISK',21,G,mono=True)
paste(im,svg('historical'),(140,430,460,460))
text(im,(114,870),'95% interval: 0.739–1.000',23,M)
paste(im,load('assets/historical-vectors-1.png'),(730,433,1060,330))
text(im,(733,784),'CSRS',27,G,True);text(im,(929,784),'NIFTY 500 RETURN',24,M,mono=True)
text(im,(733,843),'Different units. Separate scales. 81 matched dates.',25,M)
plates['history']=im

im=base('04 / THE ORIGINAL PILLARS','MODEL FAMILIES','Coverage and exclusions remain explicit; all three inputs are not available at every decision.')
title(im,'THREE ORIGINAL LENSES','One auditable framework.')
for j,(name,sub,col) in enumerate([('HAWKES','Contagion diagnostics','#ab91d9'),('RMT','Shared market structure',G),('HAMILTON','Volatility regimes','#87b6aa')]):
    x=80+j*600;card(im,(x,388,x+560,816))
    text(im,(x+35,423),'0'+str(j+1),72,col,True)
    text(im,(x+35,564),name,44,WHITE,True)
    text(im,(x+35,647),sub,28,M)
    ImageDraw.Draw(im).line((x+35,753,x+525,753),fill=col,width=3)
plates['pillars']=im

im=base('05 / RANDOM MATRIX THEORY','CLOSED WINDOW / 30 OCT 2026','Observed eigenvalue density against the Marchenko–Pastur reference. Research analysis.')
title(im,'INSIDE THE RESEARCH LAB','Structure beyond the noise.')
for x,val,label in [(80,'487','SYMBOLS'),(570,'1,000','SESSIONS'),(1060,'12','ABOVE THE EDGE'),(1510,'23.35%','LEADING SHARE')]:
    text(im,(x,332),val,52,G,True);text(im,(x,405),label,20,M,mono=True)
card(im,(80,468,1840,923));paste(im,svg('spectrum'),(112,492,1696,402))
plates['spectrum']=im

im=base('06 / SPECTRAL EVOLUTION','HISTORICAL / 2009–2026','882 sampled windows. The line describes market structure through history, not future outcomes.')
title(im,'THE LONG ARC','Watch the shared mode evolve.')
text(im,(84,327),'882',74,G,True);text(im,(262,361),'HISTORICAL WINDOWS',25,M,mono=True)
card(im,(80,463,1840,914));paste(im,svg('evolution'),(111,490,1698,394))
plates['evolution']=im

im=base('07 / CORRELATION STRUCTURE','LEADING RANK-ONE CONTRIBUTION','This is the leading mode contribution, not the full correlation matrix.')
text(im,(80,196),'The names\nbehind the\nshared mode.',72,WHITE,True)
text(im,(85,560),'22',94,G,True);text(im,(86,687),'LARGEST LOADINGS',25,M,mono=True)
text(im,(85,807),'λ₁ · ν₁ · ν₁ᵀ',40,G)
plates['correlation']=im;foregrounds['correlation']=svg('correlation')

im=base('08 / HAMILTON RESEARCH','OBSERVED COVARIATES / 2005–2026','Absorption ratio and realised volatility. These are inputs; fitted regime history is unavailable.')
title(im,'BENEATH THE MODEL','Measurements stay visible.')
text(im,(84,330),'ABSORPTION RATIO',23,G,mono=True);text(im,(565,330),'REALISED VOLATILITY',23,'#87b6aa',mono=True)
card(im,(80,418,1840,913));paste(im,svg('hamilton'),(110,454,1700,419))
plates['hamilton']=im

im=base('09 / EARLY WARNING','SAVED FORECAST / 30 OCT 2026','Saved and stale at capture. Predictive skill remains unvalidated.')
title(im,'STATE ≠ FORECAST','A forecast with its limits attached.')
for x,value,label in [(80,'7.27%','PREDICTED PROBABILITY'),(680,'12.52%','WARNING THRESHOLD'),(1280,'15','SESSION HORIZON')]:
    text(im,(x,352),value,78,G,True);text(im,(x+3,455),label,22,M,mono=True)
card(im,(80,534,1840,913));paste(im,load('captures/warning.jpg',(24,279,1230,539)),(236,565,1448,316))
plates['warning']=im

im=base('10 / EVIDENCE','RESEARCH RECORD','Unavailable results remain unavailable. The interface does not claim demonstrated predictive success.')
title(im,'SHOW THE WORK','Every result. Every limitation.')
card(im,(80,384,1840,909));paste(im,load('captures/evaluation-top.jpg',(24,266,1230,554)),(112,444,1696,405))
plates['evidence']=im

im=BACK.copy();center(im,223,'S E R A P H',134,G)
center(im,460,'See the structure.',67,WHITE)
center(im,554,'Keep the evidence.',67,WHITE)
center(im,777,'HAWKES   /   RMT   /   HAMILTON',27,M,False)
center(im,899,'SYSTEMIC RISK RESEARCH',23,G,False)
plates['outro']=im;plates['montage']=BACK.copy()
for n,p in plates.items():p.convert('RGB').save(R/'plates'/f'{n}.png')

timing=json.loads((R/'captures/globe-timing.json').read_text())
motion=[(r['ms']/1000,r['file']) for r in timing]
@lru_cache(maxsize=240)
def globe_frame(i):return load('captures/'+motion[i][1],(316,222,958,663),True)
graph_open=load('captures/intelligence-graph.jpg',(285,88,934,704),True)
ui_screen=load('captures/spectrum.jpg')
evolution_ui=load('captures/evolution.jpg')
warning_ui=load('captures/warning.jpg')
def ease(v):return 1-(1-max(0,min(1,v)))**3
def wash(im,a):
    if a>=.999:return im
    return Image.blend(Image.new('RGBA',(W,H),BG),im,max(0,a))
def zoom(im,z,cx=.5,cy=.5):
    if abs(z-1)<.001:return im
    cw=W/z;ch=H/z;left=(W-cw)*cx;top=(H-ch)*cy
    return im.transform((W,H),Image.Transform.EXTENT,(left,top,left+cw,top+ch),Image.Resampling.BICUBIC)
def moving_particles(im,t):
    d=ImageDraw.Draw(im)
    for x,y,v in particles:
        yy=(y-t*14*v)%H;alpha=int(35+35*math.sin(x+t*.8)**2)
        d.ellipse((x,yy,x+1.8,yy+1.8),fill=(190,155,65,alpha))
def render(name,t,duration):
    im=plates[name].copy()
    if name in ('hook','brand','outro'):moving_particles(im,t)
    if name=='hook':
        # Abstract rings are editorial decoration, not measured data.
        d=ImageDraw.Draw(im);cx,cy=1440,540
        for j in range(8):
            r=130+j*52+t*8;d.ellipse((cx-r,cy-r,cx+r,cy+r),outline=(114,91,34,80),width=2)
        text(im,(80,282),'EVERY MOVE.',100,WHITE,True)
        if t>.65:
            layer=Image.new('RGBA',(W,H));text(layer,(80,422+int(24*(1-ease((t-.65)/.6)))),'A BIGGER PICTURE.',88,G,True)
            im=Image.alpha_composite(im,Image.blend(Image.new('RGBA',(W,H)),layer,ease((t-.65)/.6)))
        text(im,(85,661),'MARKETS  /  STRUCTURE  /  EVIDENCE',24,M,mono=True)
        im=wash(im,ease(t/.5))
    elif name=='brand':
        d=ImageDraw.Draw(im)
        phase=ease(t/1.0)
        for j in range(4):
            r=190+80*j;d.arc((960-r,540-r,960+r,540+r),15+t*20,300+t*20,fill=(80,63,25,100),width=1)
        center(im,370,'S E R A P H',142,G)
        center(im,587,'SYSTEMIC RISK. MADE VISIBLE.',30,WHITE,False)
        length=round(1180*phase);d.line(((W-length)//2,713,(W+length)//2,713),fill=G,width=2)
        im=zoom(im,1.11-.11*phase);im=wash(im,ease(t/.35))
    elif name=='globe':
        ti=min(t,motion[-1][0]);idx=max(0,min(len(motion)-1,int(np.searchsorted([v[0] for v in motion],ti))))
        fg=globe_frame(idx)
        z=1.06-.06*ease(t/1.1)+.012*t/duration
        fw,fh=round(1160*z),round(796*z)
        paste(im,fg,(628-(fw-1160)//2,140-(fh-796)//2,fw,fh))
        # Framing keeps scientific context in the stationary caption.
    elif name=='graph':
        fg=graph_open if t<1.3 else foregrounds['graph']
        z=1.025+.018*t/duration
        paste(im,fg,(780,131,round(976*z),round(790*z)))
    elif name=='correlation':
        paste(im,foregrounds[name],(801,144,940,780))
        im=zoom(im,1+.012*ease(t/duration),.55,.5)
    elif name in ('spectrum','evolution','warning') and t<1.45:
        # Establish the actual screen before a match cut into the detail.
        im=base('ACTUAL WORKSPACE',{'spectrum':'QUANTITATIVE RESEARCH LAB','evolution':'SPECTRAL EVOLUTION','warning':'EARLY WARNING'}[name],
                'Captured from the running SERAPH interface · 18 November 2026')
        source={'spectrum':ui_screen,'evolution':evolution_ui,'warning':warning_ui}[name]
        paste(im,source,(320,157,1280,720))
        im=zoom(im,1.035-.035*ease(t/1.3))
    elif name=='pillars':
        # Ordered, brief light reveals; labels settle early and remain readable.
        for j in range(3):
            alpha=1-ease((t-j*.16)/.55)
            if alpha>0:
                veil=Image.new('RGBA',(560,428),(5,6,6,int(alpha*255)));im.alpha_composite(veil,(80+j*600,388))
    elif name=='montage':
        order=['history','spectrum','correlation','globe']
        key=order[min(3,int(t/duration*4))]
        im=plates[key].copy()
        if key=='correlation':paste(im,foregrounds[key],(801,144,940,780))
        if key=='globe':paste(im,globe_frame(160),(628,140,1160,796))
        im=zoom(im,1.008,.5,.5)
    elif name=='outro':
        d=ImageDraw.Draw(im);x=int(80+1760*min(t/1.5,1));d.line((80,720,x,720),fill=G,width=2)
        im=zoom(im,1.035-.035*ease(t/1.2));im=wash(im,min(ease(t/.4),max(0,(duration-t)/.65)))
    else:
        im=zoom(im,1.018-.018*ease(t/.8)+.004*t/duration,.5,.5)
    if name not in ('hook','brand','outro','montage'):
        # Six-frame shutter cuts: no doubled text, no cross-dissolved pages.
        im=wash(im,min(1,t/.10,(duration-t)/.10))
    return im.convert('RGB')

manifest={'duration_seconds':total,'resolution':[W,H],'fps':FPS,'capture_date':'2026-11-18',
 'sources':'New browser captures and exported SVGs from the running UI; no old screenshots used.',
 'visual_treatment':'Editorial camera moves, title reveals, chapter shutters and match cuts. Measured chart geometry is preserved.',
 'music':'Close Up — Michael Ramir C. / Mixkit','scenes':scenes}
(R/'edit-manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
if '--preview' in sys.argv:
    sheet=Image.new('RGB',(1600,1120),BG)
    for i,s in enumerate(scenes):
        im=render(s['name'],(s['end']-s['start'])*.55,s['end']-s['start']);im.save(R/'qc'/f"preview-{s['name']}.png")
        thumb=im.resize((400,225));x=(i%4)*400;y=(i//4)*280;sheet.paste(thumb,(x,y))
        ImageDraw.Draw(sheet).text((x+12,y+232),s['name'].upper(),font=font(20),fill=G)
    sheet.save(R/'qc/storyboard.jpg',quality=96);print('Storyboard ready.');sys.exit()
for s in scenes:
    name=s['name'];output=R/'segments'/f'{name}.mp4'
    if '--only' in sys.argv and name not in sys.argv[sys.argv.index('--only')+1:]:continue
    if '--resume' in sys.argv and output.exists() and output.stat().st_size>1000:continue
    print('Rendering '+name,flush=True)
    with (R/'segments'/f'{name}.log').open('w') as log:
        p=subprocess.Popen([FF,'-hide_banner','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-an','-c:v','libx264','-preset','fast','-crf','17','-pix_fmt','yuv420p','-threads','6',str(output)],stdin=subprocess.PIPE,stdout=log,stderr=log)
        for frame in range(s['frames']):
            im=render(name,frame/FPS,s['end']-s['start']);p.stdin.write(im.tobytes())
        p.stdin.close();status=p.wait()
        if status:raise RuntimeError(name+' failed')
concat=R/'assets/video.ffconcat';concat.write_text('ffconcat version 1.0\n'+'\n'.join(f"file '../segments/{s['name']}.mp4'" for s in scenes)+'\n')
with (R/'video-join.log').open('w') as log:subprocess.run([FF,'-y','-f','concat','-safe','0','-i',str(concat),'-c','copy','-movflags','+faststart',str(R/'SERAPH-Cinematic-Picture.mp4')],stdout=log,stderr=log,check=True)
print(f'Picture complete: {total:.2f} seconds',flush=True)
