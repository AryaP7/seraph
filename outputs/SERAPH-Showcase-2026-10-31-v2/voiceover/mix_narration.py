"""Fit narration to the existing edit, duck music and export a separate MP4."""
from pathlib import Path
import subprocess,json,wave,re
import numpy as np
ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
FF='C:/Program Files/ShareX/ffmpeg.exe'
SR=48000
manifest=json.loads((BASE/'edit-manifest.json').read_text())
config=json.loads((ROOT/'narration.json').read_text())
timing=json.loads((ROOT/'timing-measurement.json').read_text())
duration=manifest['duration_seconds']
track=np.zeros(round(duration*SR),dtype=np.float64)
placements=[]
def run(args,log):
    r=subprocess.run([FF,'-hide_banner','-y',*args],capture_output=True,text=True)
    (ROOT/log).write_text(r.stderr,encoding='utf-8')
    r.check_returncode()
    return r
for i,(scene,measurement,speech) in enumerate(zip(manifest['scenes'],timing,config['scenes'])):
    prefix=f"{i:02d}-{scene['name']}"
    speed=measurement['required_speed']
    if speed>1.12:raise RuntimeError('Revise script instead of rushing '+scene['name'])
    processed=ROOT/'segments'/f'{prefix}-mix.wav'
    filters=f'atempo={speed:.8f},highpass=f=75,lowpass=f=12500,loudnorm=I=-18:TP=-3:LRA=7,aresample={SR}'
    run(['-i',str(ROOT/'segments'/f'{prefix}-trimmed.wav'),'-af',filters,'-ac','1',str(processed)],f'segments/{prefix}-mix.log')
    with wave.open(str(processed)) as f:x=np.frombuffer(f.readframes(f.getnframes()),dtype='<i2').astype(float)/32768
    # Small boundary fades prevent clicks; the spoken words are not faded away.
    fade=min(int(.008*SR),len(x)//4)
    x[:fade]*=np.linspace(0,1,fade);x[-fade:]*=np.linspace(1,0,fade)
    start=scene['start']+.30
    if scene['name']=='intro':start=.48
    length=len(x)/SR
    if start+length>scene['end']-.16:raise RuntimeError('Narration crosses a cut: '+scene['name'])
    k=round(start*SR);track[k:k+len(x)]+=x
    placements.append({'scene':scene['name'],'start':start,'end':start+length,'speech_rate_multiplier':speed,'text':speech['text']})
with wave.open(str(ROOT/'narration-timeline.wav'),'w') as f:
    f.setnchannels(1);f.setsampwidth(2);f.setframerate(SR);f.writeframes((np.clip(track,-1,1)*32767).astype('<i2').tobytes())
(ROOT/'narration-timing.json').write_text(json.dumps(placements,indent=2))
def stamp(t):
    ms=round(t*1000);h,ms=divmod(ms,3600000);m,ms=divmod(ms,60000);s,ms=divmod(ms,1000)
    return f'{h:02}:{m:02}:{s:02},{ms:03}'
subs=[]
for i,p in enumerate(placements):
    words=p['text'].split();lines=[];line=''
    for word in words:
        if len(line)+len(word)>70:lines.append(line);line=word
        else:line=(line+' '+word).strip()
    if line:lines.append(line)
    subs.append(f"{i+1}\n{stamp(p['start'])} --> {stamp(p['end'])}\n"+'\n'.join(lines)+'\n')
(BASE/'SERAPH-Showcase-v2-Narrated.srt').write_text('\n'.join(subs),encoding='utf-8')
(BASE/'SERAPH-Voiceover-Script.txt').write_text('\n\n'.join(f"{p['start']:05.2f}s  {p['scene'].upper()}\n{p['text']}" for p in placements),encoding='utf-8')
graph='[0:a]volume=0.5[music];[1:a]asplit=2[voice][key];[music][key]sidechaincompress=threshold=0.045:ratio=4:attack=15:release=400:knee=3[bed];[bed][voice]amix=inputs=2:normalize=0,alimiter=limit=0.89:level=0,aresample=48000[mix]'
run(['-i',str(BASE/'SERAPH-Showcase-v2.mp4'),'-i',str(ROOT/'narration-timeline.wav'),'-filter_complex',graph,'-map','[mix]','-t',str(duration),'-c:a','pcm_s24le',str(ROOT/'mixed-master.wav')],'mix.log')
analysis=run(['-i',str(ROOT/'mixed-master.wav'),'-af','loudnorm=I=-16:TP=-1.5:LRA=8:print_format=json','-f','null','-'],'normalization-analysis.log')
stats=json.loads(re.search(r'\{\s*"input_i".*?\}',analysis.stderr,re.S).group())
norm=f"loudnorm=I=-16:TP=-1.5:LRA=8:measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:offset={stats['target_offset']}:linear=true"
run(['-i',str(BASE/'SERAPH-Showcase-v2.mp4'),'-i',str(ROOT/'mixed-master.wav'),'-map','0:v:0','-map','1:a:0','-af',norm,'-t',str(duration),'-c:v','copy','-c:a','aac','-b:a','256k','-ar','48000','-movflags','+faststart','-metadata','title=SERAPH | Narrated Showcase','-metadata','comment=AI-generated narration; actual SERAPH UI captures; historical and unvalidated outputs labelled.',str(BASE/'SERAPH-Showcase-v2-Narrated.mp4')],'narrated-export.log')
print(json.dumps({'output':'SERAPH-Showcase-v2-Narrated.mp4','duration':duration,'voice':config['voice'],'scenes':placements},indent=2))
