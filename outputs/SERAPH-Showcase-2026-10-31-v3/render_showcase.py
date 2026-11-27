"""Render C12 media showcase: genuine UI captures, original data left intact.
FFmpeg edit uses beat-timed short dips and a persistent brand frame.
"""
from pathlib import Path
import json, subprocess, math, shutil
from PIL import Image, ImageDraw, ImageFont
R=Path(__file__).resolve().parent
FF='C:/Program Files/ShareX/ffmpeg.exe'
W,H,FPS=1920,1080,30
BG='#050607'; WHITE='#eeeae1'; GOLD='#ddc577'; MUTED='#aaa99f'; LINE='#252729'
FONT=Path('C:/Windows/Fonts')
def font(n,face='segoeui.ttf'):return ImageFont.truetype(str(FONT/face),n)
def txt(im,xy,s,n=28,c=WHITE,face='segoeui.ttf',space=12):
 d=ImageDraw.Draw(im);d.multiline_text(xy,s,font=font(n,face),fill=c,spacing=space,stroke_width=0)
def card():return Image.new('RGB',(W,H),BG)
def source(name,box=None):
 im=Image.open(R/'captures'/name).convert('RGB')
 return im.crop(box) if box else im
placements=[]
def paste(im,shot,box):
 x,y,w,h=box;ratio=min(w/shot.width,h/shot.height)
 size=(round(shot.width*ratio),round(shot.height*ratio))
 assert ratio<=1.01, f'Upscaling capture {shot.size} to {box}'
 shot=shot.resize(size,Image.Resampling.LANCZOS)
 xy=(x+(w-size[0])//2,y+(h-size[1])//2);im.paste(shot,xy)
 placements.append({'input_size':list(size),'box':[*xy,*size],'scale':ratio})
 return xy,size
def heading(im,kicker,title,sub):
 txt(im,(64,112),kicker,21,GOLD,'consola.ttf')
 txt(im,(61,146),title,56,WHITE,'seguisb.ttf')
 txt(im,(65,220),sub,28,MUTED)
def side(im,kicker,title,sub,tag):
 txt(im,(64,190),kicker,22,GOLD,'consola.ttf')
 txt(im,(59,248),title,67,WHITE,'seguisb.ttf',14)
 ImageDraw.Draw(im).rectangle((64,460,150,464),fill=GOLD)
 txt(im,(64,500),sub,31,MUTED,space=15)
 txt(im,(64,785),tag,22,GOLD,'consola.ttf',10)
def note(im,s):txt(im,(64,971),s,23,MUTED)
scenes=[]
def save(name,im,beats,caption,kind='still'):
 p=R/'assets'/f'{len(scenes):02d}-{name}.png';im.save(p)
 scenes.append(dict(name=name,image=p.name,beats=beats,caption=caption,kind=kind))
# 105 BPM, 4-beat groups. Actual musical onset at 0.143 s is trimmed off.
im=card();d=ImageDraw.Draw(im)
# Abstract, non-data geometry behind the title.
for radius in [270,340,410,480,550]:
 d.ellipse((1430-radius,510-radius,1430+radius,510+radius),outline='#24231c',width=2)
for a in range(0,360,30):
 t=math.radians(a);x=1430+410*math.cos(t);y=510+410*math.sin(t)
 d.ellipse((x-5,y-5,x+5,y+5),fill=GOLD)
d.rectangle((64,208,154,213),fill=GOLD)
txt(im,(64,250),'SYSTEMIC RISK RESEARCH',25,GOLD,'consola.ttf')
txt(im,(54,330),'S E R A P H',126,WHITE,'segoeuil.ttf')
txt(im,(64,516),'Read the market.\nTrace the risk.',65,WHITE,'seguisb.ttf',7)
txt(im,(66,742),'Hawkes   /   RMT   /   Hamilton',28,MUTED,'consola.ttf')
note(im,'A visual walkthrough of the working interface.')
save('intro',im,8,'SERAPH. Read the market. Trace the risk.')

im=card();heading(im,'01 / GLOBAL COMMAND CENTRE','Start with the wider picture.','Acquisition geography, source coverage and the archived decision.')
# Real motion frame is inserted in the rendering pass.
note(im,'Map locations describe source geography; they are not geographic risk estimates.')
save('globe',im,12,'Explore source geography and the archived decision in the global command centre.','motion')

im=card();heading(im,'02 / HISTORICAL REPLAY','Put every reading in context.','Inspect the composite alongside the official Nifty 500 benchmark.')
paste(im,source('overview.png',(15,415,2500,1260)),(64,285,1792,650))
note(im,'30 APR 2020  /  Partial pillar coverage. The composite is a state score, not a loss probability.')
save('history',im,12,'Replay the composite and benchmark. The selected historical decision has partial pillar coverage.')

im=card();side(im,'03 / HAWKES','Inspect\nself-excitation.','Read the fitted parameters,\ntheir information timestamp\nand availability together.','ARCHIVED FIT\nCOVERAGE LIMITS VISIBLE')
paste(im,source('hawkes-detail-3x.png',(24,215,1545,1240)),(700,152,1156,779))
note(im,'Hawkes is retained as a contagion diagnostic. An archived fit is not a fresh observation.')
save('hawkes',im,12,'Hawkes: inspect the archived fit, its information timestamp and availability limits.')

im=card();heading(im,'04 / RANDOM MATRIX THEORY','See structure beyond the noise.','Empirical eigenvalues against the Marchenko–Pastur reference.')
paste(im,source('spectrum-detail-3x.png',(20,290,1620,945)),(64,290,1792,650))
note(im,'30 OCT 2026  /  487 stocks. 1,000 sessions. Historical spectral diagnostics.')
save('spectrum',im,12,'Compare the empirical spectrum with the Marchenko–Pastur reference for this window.')

im=card();heading(im,'05 / SPECTRAL EVOLUTION','Follow the market’s shared movement.','Watch the leading mode’s share of variance change across historical windows.')
paste(im,source('evolution-panel-0.png'),(64,280,1792,665))
note(im,'Historical coupling dynamics; rising coupling does not establish advance-warning skill.')
save('evolution',im,12,'Follow the leading mode through history. Coupling describes structure, not proven foresight.')

im=card();side(im,'06 / CORRELATION STRUCTURE','Inspect the\nmarket mode.','Explore the contribution\nof the leading eigenvector\nacross individual names.','RANK-ONE CONTRIBUTION\n22 LARGEST LOADINGS')
paste(im,source('correlation-detail-3x.png',(12,355,1620,2008)),(840,130,1016,810))
note(im,'This view shows one market-mode contribution, not the full correlation matrix.')
save('correlation',im,12,'Inspect the market-mode contribution over the 22 largest loadings. This is a rank-one surface.')

im=card();heading(im,'07 / HAMILTON RESEARCH WORKSPACE','Examine the inputs to regime research.','Absorption ratio and realised volatility across the historical record.')
paste(im,source('hamilton-panel-2.png'),(64,300,1792,625))
note(im,'These are observed covariates. This installation’s regime-history columns are unpopulated.')
save('hamilton',im,12,'The Hamilton workspace exposes the observed covariates. Unpopulated regime histories stay identified.')

im=card();heading(im,'08 / EARLY WARNING','Keep forecasts explicit.','Probability. Threshold. Horizon. One clearly identified research forecast.')
paste(im,source('warning.png',(10,0,2506,620)),(64,340,1792,480))
note(im,'30 OCT 2026  /  Predictive skill remains unvalidated. A no-warning state is not a guarantee.')
save('warning',im,12,'Read the forecast against its threshold and horizon. Predictive skill remains unvalidated.')

im=card();heading(im,'09 / EVALUATION','Make the evidence inspectable.','Pre-registered design, ablation scope and explicit reasons for unavailable results.')
paste(im,source('evaluation.png',(10,0,2506,620)),(64,325,1792,485))
note(im,'The selected run retains unavailable cells with their reasons; it does not manufacture a ranking.')
save('evidence',im,12,'Inspect the registered design and unavailable evaluation cells, each retained with a reason.')

im=card();txt(im,(64,199),'S E R A P H',108,WHITE,'segoeuil.ttf')
txt(im,(66,368),'Explore. Measure. Explain.',64,WHITE,'seguisb.ttf')
for x,c,name,desc in [(66,'#a58bd8','HAWKES','Contagion diagnostics'),(676,'#ddc577','RMT','Spectral structure'),(1286,'#89b6a8','HAMILTON','Regime research')]:
 d=ImageDraw.Draw(im);d.line((x,541,x+540,541),fill=c,width=3)
 txt(im,(x,578),name,32,c,'consola.ttf');txt(im,(x,632),desc,28,MUTED)
txt(im,(66,789),'Three analytical lenses. One research interface.',35,WHITE)
note(im,'Research prototype  /  Predictive skill is not established.')
save('outro',im,12,'SERAPH. Three analytical lenses. One research interface. A research prototype.')

# Exact frame-quantised beat boundaries; overlap is incorporated, not subtracted.
beat=60/105;running=0;xf=10
for i,s in enumerate(scenes):
 s['start_frame']=round(running*beat*FPS);running+=s['beats']
 s['end_frame']=round(running*beat*FPS)
 s['frames']=s['end_frame']-s['start_frame']+(xf if i<len(scenes)-1 else 0)
 s['duration']=s['frames']/FPS
TOTAL=round(running*beat*FPS)/FPS
(R/'edit-manifest.json').write_text(json.dumps({'duration_seconds':TOTAL,'resolution':[W,H],'fps':FPS,'transition':'10-frame fade-through-black; persistent brand overlay','audio':'Close Up — Michael Ramir C. / Mixkit Stock Music Free License; no narration','audio_trim_seconds':0.143,'scenes':scenes,'placement_checks':placements},indent=2),encoding='utf8')

def run(args,log):
 with (R/log).open('w',encoding='utf8') as f:
  p=subprocess.run([FF,'-hide_banner','-y',*args],cwd=R,stdout=f,stderr=subprocess.STDOUT)
 if p.returncode:raise RuntimeError(f'FFmpeg failed: {log}')

# Persistent overlay avoids a doubled/fading brand during every page change.
brand=Image.new('RGBA',(W,H),(0,0,0,0));d=ImageDraw.Draw(brand)
d.rectangle((0,0,W,89),fill=BG);txt(brand,(64,27),'S E R A P H',28,GOLD,'seguisb.ttf')
txt(brand,(1340,31),'INTERFACE WALKTHROUGH',20,MUTED,'consola.ttf')
d.line((64,83,1856,83),fill=LINE,width=1)
d.rectangle((0,1017,W,H),fill=BG);d.line((64,1021,1856,1021),fill=LINE,width=2)
txt(brand,(64,1040),'NSE / SYSTEMIC RISK RESEARCH',17,MUTED,'consola.ttf')
txt(brand,(1465,1040),'ACTUAL UI CAPTURES',17,MUTED,'consola.ttf')
brand.save(R/'assets/brand-overlay.png')

if '--cards-only' in __import__('sys').argv:print('Cards prepared'); raise SystemExit(0)
for i,s in enumerate(scenes):
 out=R/'segments'/f'{i:02d}-{s["name"]}.mp4'
 args=['-loop','1','-framerate','30','-i',str(R/'assets'/s['image'])]
 if s['kind']=='motion':
  count=len(list((R/'captures/globe-motion').glob('*.jpg')))
  args+=['-framerate',str(count/s['duration']),'-i',str(R/'captures/globe-motion/%04d.jpg')]
  # Re-time authentic capture frames for the short showcase shot.
  graph='[1:v]crop=1920:730:0:100,scale=1704:648:flags=lanczos,fps=30,setsar=1[shot];[0:v][shot]overlay=108:295:shortest=1,format=yuv420p[v]'
 else:graph='[0:v]format=yuv420p[v]'
 run([*args,'-filter_complex_threads','2','-filter_complex',graph,'-map','[v]','-frames:v',str(s['frames']),'-an','-c:v','libx264','-crf','16','-preset','fast','-threads','4','-video_track_timescale','15360',str(out)],f'segments/{i:02d}.log')
 print(f'Rendered {i+1}/{len(scenes)}: {s["name"]}',flush=True)

args=[]
for i,s in enumerate(scenes):args+=['-i',str(R/'segments'/f'{i:02d}-{s["name"]}.mp4')]
args+=['-loop','1','-framerate','30','-i',str(R/'assets/brand-overlay.png'),'-ss','0.143','-i',str(R/'assets/close-up-michael-ramir.mp3')]
g=[];prev='0:v'
for i,s in enumerate(scenes[1:],1):
 tag=f'x{i}';g.append(f'[{prev}][{i}:v]xfade=transition=fadeblack:duration={xf/FPS:.9f}:offset={s["start_frame"]/FPS:.9f}[{tag}]');prev=tag
n=len(scenes)
g.append(f'[{prev}][{n}:v]overlay=0:0:shortest=1,drawbox=x=64:y=1020:w=1792:h=3:color=0xDDC577:t=fill,fade=t=in:d=0.4,fade=t=out:st={TOTAL-0.7}:d=0.7,format=yuv420p[v]')
# Peak-safe, even soundtrack with a deliberate ending.
g.append(f'[{n+1}:a]atrim=duration={TOTAL},asetpts=PTS-STARTPTS,afade=t=in:d=0.55,afade=t=out:st={TOTAL-3.5}:d=3.5,loudnorm=I=-16:TP=-1.8:LRA=9,aresample=48000[a]')
run([*args,'-filter_complex_threads','2','-filter_complex',';'.join(g),'-map','[v]','-map','[a]','-t',str(TOTAL),'-c:v','libx264','-crf','16','-preset','medium','-threads','4','-c:a','aac','-b:a','256k','-ar','48000','-movflags','+faststart','-metadata','title=SERAPH — Interface Showcase / Updated UI','-metadata','comment=Genuine UI captures. Music: Close Up by Michael Ramir C., Mixkit Stock Music Free License. Research limitations retained.',str(R/'SERAPH-Showcase-Remastered.mp4')],'final-render.log')

def stamp(v):
 ms=round(v*1000);h,ms=divmod(ms,3600000);m,ms=divmod(ms,60000);s,ms=divmod(ms,1000)
 return f'{h:02}:{m:02}:{s:02},{ms:03}'
(R/'SERAPH-Showcase-Remastered.srt').write_text('\n\n'.join(f'{i+1}\n{stamp(s["start_frame"]/FPS)} --> {stamp(s["end_frame"]/FPS)}\n{s["caption"]}' for i,s in enumerate(scenes)),encoding='utf8')
for i,s in enumerate(scenes):
 sec=(s['start_frame']+s['end_frame'])/2/FPS
 run(['-ss',str(sec),'-i',str(R/'SERAPH-Showcase-Remastered.mp4'),'-frames:v','1',str(R/'qc'/f'final-{i:02d}.png')],f'qc/final-{i:02d}.log')
print(f'COMPLETE: {TOTAL:.3f} sec, 1920 x 1080, 30 fps',flush=True)
