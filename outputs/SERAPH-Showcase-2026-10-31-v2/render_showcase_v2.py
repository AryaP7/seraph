"""Output-only media edit. No SERAPH application files are changed."""
from pathlib import Path
import json, subprocess, sys, math
from PIL import Image, ImageDraw, ImageFont

ROOT=Path(__file__).resolve().parent
FF=Path('C:/Program Files/ShareX/ffmpeg.exe')
W,H,FPS=1920,1080,30
BG='#080808'; PANEL='#111110'; GOLD='#e3c76a'; WHITE='#f1eee7'; MUTED='#b7b3a8'; DIM='#655f50'; RED='#e06b5f'
for d in ('plates','segments','qc','motion'):(ROOT/d).mkdir(exist_ok=True)
def font(size,bold=False,mono=False):
    name='consola.ttf' if mono else ('seguisb.ttf' if bold else 'segoeui.ttf')
    return ImageFont.truetype('C:/Windows/Fonts/'+name,size)
def txt(im,xy,text,size=28,color=WHITE,bold=False,mono=False):
    ImageDraw.Draw(im).multiline_text(xy,text,font=font(size,bold,mono),fill=color,spacing=12,anchor='la')
def wrap(im,text,x,y,width,size=28,color=MUTED,bold=False):
    draw=ImageDraw.Draw(im); out=[]; line=''
    for word in text.split():
        test=(line+' '+word).strip()
        if draw.textlength(test,font=font(size,bold))>width and line:out.append(line);line=word
        else:line=test
    if line:out.append(line)
    txt(im,(x,y),'\n'.join(out),size,color,bold)
    return y+len(out)*(size+12)
def panel(im,box,r=24):ImageDraw.Draw(im).rounded_rectangle(box,r,fill=PANEL,outline='#2c2921',width=2)
def paste(im,file,box,crop=None):
    p=Path(file); p=p if p.is_absolute() else ROOT/p
    img=Image.open(p).convert('RGBA')
    if crop:img=img.crop(crop)
    x,y,w,h=box; scale=min(w/img.width,h/img.height)
    img=img.resize((round(img.width*scale),round(img.height*scale)),Image.Resampling.LANCZOS)
    im.alpha_composite(img,(int(x+(w-img.width)/2),int(y+(h-img.height)/2)))
def base(chapter,badge,note):
    im=Image.new('RGBA',(W,H),BG);d=ImageDraw.Draw(im)
    for y in range(144,972,96):d.line((80,y,1840,y),fill='#0f0f0d')
    txt(im,(80,38),'S E R A P H',30,GOLD,True)
    txt(im,(500,43),chapter,23,MUTED,mono=True)
    f=font(20,mono=True); tw=d.textlength(badge,font=f);txt(im,(1840-tw,45),badge,20,GOLD,mono=True)
    d.line((80,98,1840,98),fill='#393326',width=2)
    d.line((80,977,1840,977),fill='#393326',width=2)
    txt(im,(80,997),note,25,MUTED)
    return im
def save(im,name):
    p=ROOT/'plates'/f'{name}.png';im.convert('RGB').save(p);return p

plates={}
im=base('VISUAL SHOWCASE','RESEARCH PROTOTYPE','Hawkes  /  Random Matrix Theory  /  Hamilton')
paste(im,'captures/globe.jpg',(1040,130,800,800),(344,85,940,710))
txt(im,(80,230),'S E R A P H',112,GOLD,True)
txt(im,(86,410),'Market risk.\nMade visible.',73,WHITE,True)
txt(im,(89,646),'Explore the system behind the score.',32,MUTED)
txt(im,(89,797),'MEASURE   /   EXPLAIN   /   EXPLORE',25,GOLD,mono=True)
plates['intro']=save(im,'intro')

globe_base=base('01  /  GEOGRAPHIC CONTEXT','CAPTURED 31 OCT 2026','Source geography and story counts; the map is not a geographic risk estimate.')
txt(globe_base,(80,200),'Global\nperspective.',72,WHITE,True)
wrap(globe_base,'Explore the globe and see where the source record comes from.',80,440,430,31)
panel(globe_base,(80,653,505,852))
txt(globe_base,(108,681),'SOURCE CONTEXT',23,GOLD,mono=True)
wrap(globe_base,'Registered jurisdictions. Visible coverage. Explicit gaps.',108,727,365,28)
paste(globe_base,'captures/globe.jpg',(550,130,1290,800),(344,80,1263,716))
plates['globe']=save(globe_base,'globe')
timing=json.loads((ROOT/'captures/globe-timing.json').read_text())
for i,row in enumerate(timing):
    fr=globe_base.copy()
    # The actual rotating globe remains footage, not a generated animation.
    paste(fr,'captures/'+row['file'],(550,130,1290,800),(344,80,1263,716))
    fr.convert('RGB').save(ROOT/'motion'/f'{i:04d}.png')

im=base('02  /  HISTORICAL REPLAY','30 APR 2020  |  PARTIAL COVERAGE','The CSRS describes the risk state. It is not a probability of a future market loss.')
txt(im,(80,136),'Read the market in context.',61,WHITE,True)
panel(im,(80,250,690,926)); panel(im,(720,250,1840,926))
txt(im,(115,277),'COMPOSITE SYSTEMIC RISK',23,GOLD,mono=True)
paste(im,'assets/historical-vectors-0.png',(130,336,510,510))
txt(im,(126,851),'95% interval  0.739–1.000',27,MUTED)
txt(im,(760,277),'SCORE + MARKET HISTORY',23,GOLD,mono=True)
paste(im,'assets/historical-vectors-1.png',(755,370,1045,310))
txt(im,(768,714),'CSRS',26,GOLD,True);txt(im,(935,714),'Nifty 500 close-to-close return',26,MUTED)
wrap(im,'Two different units. Read each series on its own scale.',768,772,970,29)
txt(im,(768,862),'81 dates matched to the official benchmark',25,MUTED)
plates['history']=save(im,'history')

im=base('03  /  ATTRIBUTION','SELECTED HISTORICAL DECISION','Only RMT contributed to this observation. Unavailable inputs are not measured zeros.')
txt(im,(80,138),'Know what drives the score.',61,WHITE,True)
txt(im,(83,232),'Three original pillars. Their availability stays visible.',31,MUTED)
panel(im,(80,330,1840,903))
txt(im,(120,370),'MODEL INPUT',23,GOLD,mono=True);txt(im,(602,370),'SIGNED CONTRIBUTION TO CSRS',23,GOLD,mono=True)
paste(im,'assets/historical-vectors-2.png',(590,447,1185,288))
for name,desc,y in [('HAWKES','Not used at this decision',449),('RMT','+0.9899 score units',549),('HAMILTON','Not used at this decision',648)]:
    txt(im,(123,y),name,31,WHITE,True);txt(im,(123,y+43),desc,23,MUTED)
txt(im,(123,817),'Dashed tracks identify excluded inputs.',28,MUTED)
plates['attribution']=save(im,'attribution')

im=base('04  /  QUANTITATIVE RESEARCH','CLOSED WINDOW  |  30 OCT 2026','RMT compares the observed eigenvalue spectrum with the Marchenko–Pastur reference.')
txt(im,(80,137),'Look inside market structure.',61,WHITE,True)
for x,value,label in [(80,'487','SYMBOLS'),(515,'1,000','SESSIONS'),(950,'12','EIGENVALUES ABOVE EDGE'),(1385,'23.35%','LEADING MODE SHARE')]:
    txt(im,(x,245),value,53,GOLD,True);txt(im,(x,316),label,20,MUTED,mono=True)
panel(im,(80,390,1840,930))
paste(im,'assets/spectrum-vectors-0.png',(112,417,1696,477))
plates['spectrum']=save(im,'spectrum')

im=base('05  /  SPECTRAL EVOLUTION','HISTORICAL ATLAS  |  2009–2026','Leading eigenvalue share across 882 sampled windows; this is descriptive market structure.')
txt(im,(80,139),'See the long arc.',68,WHITE,True)
txt(im,(83,240),'Follow the leading market mode through changing regimes.',32,MUTED)
panel(im,(80,345,1840,855))
paste(im,'assets/evolution-vectors-0.png',(110,373,1700,443))
txt(im,(108,892),'882 windows',28,GOLD,True);txt(im,(570,892),'5-session sampling stride',28,MUTED);txt(im,(1235,892),'2009 → 2026',28,MUTED)
plates['evolution']=save(im,'evolution')

im=base('06  /  CORRELATION STRUCTURE','RANK-ONE CONTRIBUTION','This is the leading mode’s contribution, not the full correlation matrix.')
txt(im,(80,161),'Inspect the\nshared mode.',66,WHITE,True)
wrap(im,'A closer look at the 22 names with the largest loadings in the selected window.',82,384,615,32)
panel(im,(80,615,700,869))
txt(im,(114,646),'λ₁ · ν₁ · ν₁ᵀ',47,GOLD,True)
wrap(im,'The market-mode contribution to pairwise correlation.',114,726,540,29)
panel(im,(740,128,1840,936))
paste(im,'assets/correlation-vectors-0.png',(830,148,940,770))
plates['correlation']=save(im,'correlation')

im=base('07  /  EARLY WARNING','SAVED FORECAST  |  30 OCT 2026','Saved and stale at capture. Predictive skill has not been validated.')
txt(im,(80,136),'Separate state from forecast.',60,WHITE,True)
txt(im,(83,234),'Probability, threshold and horizon — together.',32,MUTED)
panel(im,(80,331,1840,777))
paste(im,'captures/warning-nov17.jpg',(109,354,1702,395),(23,265,1233,529))
panel(im,(80,814,1840,933),18)
txt(im,(110,844),'RESEARCH STATUS',22,GOLD,mono=True)
txt(im,(430,839),'Unvalidated. “No warning” does not mean “no risk.”',31,WHITE,True)
plates['warning']=save(im,'warning')

# Brief, native-size full-interface shots establish context before details.
context_plates={}
for name,shot,title,note in [
    ('spectrum','spectrum-nov17.jpg','QUANTITATIVE RESEARCH LAB','Open the research workspace, then inspect the chart.'),
    ('evolution','evolution-nov17.jpg','SPECTRAL EVOLUTION','Move from the workspace to the historical detail.'),
    ('warning','warning-nov17.jpg','EARLY WARNING','The saved forecast retains its stale and unvalidated labels.')]:
    ctx=base('WORKSPACE VIEW',title,note)
    paste(ctx,'captures/'+shot,(320,170,1280,720))
    context_plates[name]=save(ctx,name+'-context')

im=base('SERAPH  /  RESEARCH PROTOTYPE','INTERFACE SHOWCASE','Music: “Close Up” — Michael Ramir C. / Mixkit')
txt(im,(80,167),'S E R A P H',107,GOLD,True)
txt(im,(84,342),'Measure. Explain. Explore.',67,WHITE,True)
for x,n,sub in [(80,'HAWKES','Contagion diagnostics'),(680,'RMT','Market structure'),(1280,'HAMILTON','Regime dynamics')]:
    panel(im,(x,523,x+560,701));txt(im,(x+32,557),n,34,GOLD,True);txt(im,(x+32,618),sub,27,MUTED)
txt(im,(84,789),'Actual interface captures. Explicit research limits.',35,WHITE,True)
txt(im,(84,853),'A visual tour of the system — not a claim of predictive success.',28,MUTED)
plates['outro']=save(im,'outro')

names=['intro','globe','history','attribution','spectrum','evolution','correlation','warning','outro']
bars=[2,4,4,3,4,4,4,4,3]
captions=[
 'SERAPH. Market risk, made visible.',
 'Explore the globe, source jurisdictions and coverage. Geography is context, not a risk estimate.',
 'Read the historical composite alongside market returns. The risk state is not a future-loss probability.',
 'Inspect Hawkes, RMT and Hamilton contributions. Excluded inputs remain visible.',
 'Compare the observed spectrum with its random-matrix reference.',
 'Follow market structure across 882 historical windows.',
 'Inspect the leading market mode contribution, separate from the full correlation matrix.',
 'Read the saved probability, warning threshold and horizon. The forecast is stale and unvalidated.',
 'SERAPH. Measure. Explain. Explore. A research prototype.'
]
bounds=[0]; bar_seconds=240/105
for b in bars:bounds.append(round((bounds[-1]/FPS+b*bar_seconds)*FPS))
durations=[(bounds[i+1]-bounds[i])/FPS for i in range(len(names))]
total=bounds[-1]/FPS
manifest={'duration_seconds':total,'resolution':[W,H],'fps':FPS,
 'capture_dates':['2026-10-31','2026-11-17'],
 'visual_sources':'Actual browser captures and actual UI SVGs. Chart colours retain source alpha. Editorial titles are added outside the UI.',
 'audio':{'track':'Close Up','artist':'Michael Ramir C.','source':'https://mixkit.co/free-stock-music/tag/technology/','license':'https://mixkit.co/license/#musicFree','music_offset_seconds':0.940408,'cut_grid_bpm':105},
 'scenes':[{'name':n,'start':bounds[i]/FPS,'end':bounds[i+1]/FPS,'caption':captions[i]} for i,n in enumerate(names)]}
(ROOT/'edit-manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
def stamp(sec):
    ms=round(sec*1000);h,ms=divmod(ms,3600000);m,ms=divmod(ms,60000);s,ms=divmod(ms,1000)
    return f'{h:02}:{m:02}:{s:02},{ms:03}'
(ROOT/'SERAPH-Showcase-v2.srt').write_text('\n'.join(f'{i+1}\n{stamp(bounds[i]/FPS)} --> {stamp(bounds[i+1]/FPS)}\n{c}\n' for i,c in enumerate(captions)),encoding='utf-8')
if '--plates-only' in sys.argv:
    print('Plates and manifest ready.',flush=True);sys.exit()
def run(args,log):
    with (ROOT/log).open('w',encoding='utf-8') as out:
        subprocess.run([str(FF),'-hide_banner','-y',*args],stdout=out,stderr=out,check=True,cwd=ROOT)
for i,(name,d) in enumerate(zip(names,durations)):
    print(f'Rendering {i+1}/{len(names)}: {name}',flush=True)
    if name=='globe':
        rows=['ffconcat version 1.0']
        for j,row in enumerate(timing):
            dt=((timing[j+1]['ms']-row['ms'])/1000 if j<len(timing)-1 else .064)
            rows += [f"file '../motion/{j:04d}.png'",f'duration {dt:.6f}']
        rows += [f"file '../motion/{len(timing)-1:04d}.png'"]
        concat=ROOT/'assets/globe.ffconcat';concat.write_text('\n'.join(rows)+'\n')
        inputs=['-f','concat','-safe','0','-i',str(concat)]
        vf=f'fps={FPS},tpad=stop_mode=clone:stop_duration=2'
    else:
        inputs=['-loop','1','-framerate',str(FPS),'-i',str(plates[name])];vf='null'
    if name=='intro':vf+=',fade=t=in:d=0.25'
    if name=='outro':vf+=f',fade=t=out:st={d-0.7}:d=0.7'
    vf+=',format=yuv420p'
    if name in context_plates:
        inputs=['-loop','1','-framerate',str(FPS),'-i',str(context_plates[name]),
                '-loop','1','-framerate',str(FPS),'-i',str(plates[name])]
        first=round(bar_seconds*FPS)
        graph=f'[0:v]trim=end_frame={first},setpts=PTS-STARTPTS[a];[1:v]trim=end_frame={bounds[i+1]-bounds[i]-first},setpts=PTS-STARTPTS[b];[a][b]concat=n=2:v=1:a=0,format=yuv420p[v]'
        filt=['-filter_complex',graph,'-map','[v]']
    else:filt=['-vf',vf]
    run([*inputs,*filt,'-frames:v',str(bounds[i+1]-bounds[i]),'-an','-c:v','libx264','-preset','fast','-crf','17','-threads','4',str(ROOT/'segments'/f'{i:02d}-{name}.mp4')],f'segments/{i:02d}.log')
join=ROOT/'assets/edit.ffconcat';join.write_text('ffconcat version 1.0\n'+'\n'.join(f"file '../segments/{i:02d}-{name}.mp4'" for i,name in enumerate(names))+'\n')
print('Mixing music and final export',flush=True)
af=f'atrim=start=0.940408:duration={total},asetpts=PTS-STARTPTS,afade=t=in:d=0.18,afade=t=out:st={total-1.8}:d=1.8,loudnorm=I=-16:TP=-1.5:LRA=9'
run(['-f','concat','-safe','0','-i',str(join),'-i',str(ROOT/'assets/close-up-michael-ramir.mp3'),'-map','0:v','-map','1:a','-af',af,'-t',str(total),'-c:v','copy','-c:a','aac','-b:a','256k','-ar','48000','-movflags','+faststart','-metadata','title=SERAPH | Visual Showcase v2','-metadata','comment=Actual application captures with editorial close-ups. Historical and unvalidated research labelled.',str(ROOT/'SERAPH-Showcase-v2.mp4')],'final-render.log')
print(f'COMPLETE: {total:.2f} seconds',flush=True)
