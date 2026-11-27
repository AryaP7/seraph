from pathlib import Path
from functools import lru_cache
import json,math,subprocess,sys
import numpy as np
from PIL import Image,ImageDraw,ImageFont
import motion_library as motion
R=Path(__file__).resolve().parent;OLD=R.parent/'SERAPH-Cinematic-2026-11-18'
FF='C:/Program Files/ShareX/ffmpeg.exe'
W,H,FPS=1920,1080,30
G='#e3c76a';WHITE='#f4f0e7';M='#b6b0a4'
manifest=json.loads((R/'edit-manifest.json').read_text(encoding='utf-8'))
@lru_cache(maxsize=60)
def font(size,bold=False,mono=False):return ImageFont.truetype('C:/Windows/Fonts/'+('consola.ttf' if mono else 'seguisb.ttf' if bold else 'segoeui.ttf'),size)
def txt(im,xy,s,size=30,c=WHITE,bold=False,mono=False):ImageDraw.Draw(im).multiline_text(xy,s,font=font(size,bold,mono),fill=c,spacing=12)
def fit(src,w,h):
    k=min(w/src.width,h/src.height);return src.resize((round(src.width*k),round(src.height*k)),Image.Resampling.LANCZOS)
def paste(im,src,box):
    x,y,w,h=box;p=fit(src,w,h);im.paste(p,(round(x+(w-p.width)/2),round(y+(h-p.height)/2)))
def card(im,box):ImageDraw.Draw(im).rounded_rectangle(box,22,fill='#0d0e0e',outline='#473e2a',width=1)
def ease(v):return 1-(1-max(0,min(1,v)))**3
back=Image.open(OLD/'plates/montage.png').convert('RGB')
def base(chapter,status,note):
    im=back.copy();d=ImageDraw.Draw(im);d.line((80,104,1840,104),fill='#403724',width=1)
    txt(im,(80,42),'S E R A P H',27,G,True);txt(im,(480,47),chapter,20,M,mono=True)
    tw=d.textlength(status,font=font(19,mono=True));txt(im,(1840-tw,48),status,19,G,mono=True)
    d.line((80,968,1840,968),fill='#403724',width=1);txt(im,(80,994),note,24,M)
    return im
timing=json.loads((OLD/'captures/globe-timing.json').read_text(encoding='utf-8'))
@lru_cache(maxsize=240)
def globe_capture(i):
    from PIL import ImageEnhance
    p=Image.open(OLD/'captures'/timing[i]['file']).convert('RGB').crop((316,222,958,663))
    return ImageEnhance.Brightness(p).enhance(1.12)
def globe_frame(t,dur):
    conceptual=t<3.25
    note=('Illustrative global connections; the actual source map follows.' if conceptual else
          'Source locations and evidence links; geographic colour is not measured market risk.')
    im=base('01 / GLOBAL CONTEXT','SOURCE GEOGRAPHY',note)
    txt(im,(80,202),'The world.\nIn context.',78,WHITE,True)
    txt(im,(84,438),'Sources. Locations.\nCoverage.',34,M)
    txt(im,(84,734),'EXPLORE THE\nSOURCE RECORD',25,G,mono=True)
    if conceptual:
        # Same rotating globe selected by the user, reframed in the original design.
        im=motion.globe(im,t+1,cx=1270,cy=530,r=365,lon=40+t*7,labels=True)
    else:
        tt=t-3.25;i=min(len(timing)-1,int(np.searchsorted([v['ms']/1000 for v in timing],tt)))
        z=1.025-.025*ease(tt/.7)+.01*tt/(dur-3.25)
        fw,fh=round(1160*z),round(796*z)
        paste(im,globe_capture(i),(628-(fw-1160)//2,140-(fh-796)//2,fw,fh))
        txt(im,(660,145),'ACTUAL SERAPH',20,G,mono=True)
    return im
def pillars_frame(t,dur):
    im=base('04 / THE ORIGINAL PILLARS','MODEL FAMILIES','Illustrative model animations. Coverage and exclusions remain explicit in the research views.')
    txt(im,(84,150),'THREE ORIGINAL LENSES',23,G,mono=True)
    txt(im,(80,202),'One auditable framework.',66,WHITE,True)
    if t<2.1:
        layer=Image.new('RGB',(W,H));d=ImageDraw.Draw(layer)
        for j,(name,desc) in enumerate([('HAWKES','Contagion diagnostics'),('RMT','Shared market structure'),('HAMILTON','Volatility regimes')]):
            x=80+j*600;card(im,(x,354,x+560,920));cx=x+280
            for k in range(4):motion.ring(d,cx,570,90+k*27,t*(1 if j%2 else -1)+j,2 if k==1 else 1,motion.G if k==1 else (93,76,46),3)
            d.ellipse((cx-4,566,cx+4,574),fill=motion.WHITE)
            tw=ImageDraw.Draw(im).textlength(name,font=font(40,True));txt(im,(cx-tw/2,775),name,40,G,True)
            tw=ImageDraw.Draw(im).textlength(desc,font=font(26));txt(im,(cx-tw/2,843),desc,26,M)
        return motion.glow(im,layer,1.1)
    j=min(2,int((t-2.1)/3.2));local=t-2.1-j*3.2
    name,heading,desc=[('hawkes','Hawkes','Event clustering\nContagion diagnostics'),('rmt','RMT','Shared structure\nMarket eigenmodes'),('hamilton','Hamilton','Changing states\nVolatility regimes')][j]
    txt(im,(84,397),'0'+str(j+1),35,G,mono=True);txt(im,(80,457),heading,72,WHITE,True)
    txt(im,(84,573),desc,32,M);txt(im,(84,799),'ILLUSTRATIVE ANIMATION',21,G,mono=True)
    card(im,(690,354,1840,920))
    layer=Image.new('RGB',(W,H))
    if name=='rmt':layer=motion.surface(layer,local+.8)
    else:layer=motion.wavefield(layer,local+.8,name)
    crop=layer.crop((680,260,1870,900));paste(im,crop,(720,375,1090,520))
    return im
def render(name,t,dur):
    im=globe_frame(t,dur) if name=='globe' else pillars_frame(t,dur)
    return Image.blend(Image.new('RGB',(W,H),'#050606'),im,min(1,t/.10,(dur-t)/.10))

if '--preview' in sys.argv:
    samples=[('globe',1.7),('globe',5),('pillars',1.1),('pillars',3.5),('pillars',6.7),('pillars',10)]
    sheet=Image.new('RGB',(1440,920),'#050606')
    for i,(name,t) in enumerate(samples):
        dur=9.133333 if name=='globe' else 11.7;im=render(name,t,dur)
        im.save(R/'qc'/f'insert-{name}-{t}.jpg',quality=96)
        x=(i%3)*480;y=(i//3)*460;sheet.paste(im.resize((480,270)),(x,y))
        ImageDraw.Draw(sheet).text((x+10,y+285),f'{name} +{t}s',font=font(22),fill=G)
    sheet.save(R/'qc/Insert-storyboard.jpg',quality=96);print('Insert storyboard ready.');sys.exit()
for s in manifest['scenes']:
    if s['name'] not in ('globe','pillars'):continue
    name=s['name'];print('Rendering '+name,flush=True)
    with (R/'segments'/f'{name}.log').open('w') as log:
        p=subprocess.Popen([FF,'-hide_banner','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-an','-c:v','libx264','-preset','fast','-crf','17','-pix_fmt','yuv420p','-threads','6',str(R/'segments'/f'{name}.mp4')],stdin=subprocess.PIPE,stdout=log,stderr=log)
        for f in range(s['frames']):p.stdin.write(render(name,f/FPS,s['end']-s['start']).tobytes())
        p.stdin.close()
        if p.wait():raise RuntimeError(name+' failed')
concat=R/'assets/picture.ffconcat';concat.write_text('ffconcat version 1.0\n'+'\n'.join(f"file '../segments/{s['name']}.mp4'" for s in manifest['scenes'])+'\n',encoding='utf-8')
with (R/'picture-join.log').open('w') as log:subprocess.run([FF,'-y','-f','concat','-safe','0','-i',str(concat),'-c','copy','-movflags','+faststart',str(R/'SERAPH-Refined-Picture.mp4')],stdout=log,stderr=log,check=True)
print('Revised picture complete: 88.3 seconds.',flush=True)
