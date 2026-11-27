from pathlib import Path
import json,subprocess,wave,re,sys
import numpy as np
from scipy.signal import butter,sosfilt
R=Path(__file__).resolve().parent;V=R/'voiceover';FF='C:/Program Files/ShareX/ffmpeg.exe';SR=48000
duration=json.loads((R/'edit-manifest.json').read_text())['duration_seconds']
cfg=json.loads((V/'narration.json').read_text());placements=[]
track=np.zeros(round(duration*SR))
def run(args,log):
    p=subprocess.run([FF,'-hide_banner','-y',*args],capture_output=True,text=True)
    (R/log).write_text(p.stderr,encoding='utf-8');p.check_returncode();return p
def readwav(path):
    with wave.open(str(path)) as f:return np.frombuffer(f.readframes(f.getnframes()),dtype='<i2').astype(float)/32768
def writewav(path,x):
    with wave.open(str(path),'w') as f:f.setnchannels(1);f.setsampwidth(2);f.setframerate(SR);f.writeframes((np.clip(x,-1,1)*32767).astype('<i2').tobytes())
issues=[]
for i,s in enumerate(cfg['scenes']):
    stem=f"{i:02d}-{s['name']}";raw=V/(stem+'.wav')
    run(['-i',str(V/(stem+'.mp3')),'-ac','1','-ar',str(SR),str(raw)],'voiceover/decode.log')
    x=readwav(raw);ids=np.where(np.abs(x)>10**(-47/20))[0];x=x[max(0,ids[0]-3840):min(len(x),ids[-1]+3840)]
    trimmed=V/(stem+'-trim.wav');writewav(trimmed,x)
    speed=max(1,(len(x)/SR)/(s['end']-s['start']))
    if speed>1.15:issues.append((s['name'],round(len(x)/SR,3),round(speed,3)))
    placements.append({**s,'natural_seconds':len(x)/SR,'speed':speed})
(V/'fit-report.json').write_text(json.dumps(placements,indent=2))
if issues:print('REVISE:',issues);sys.exit(2)
if '--measure' in sys.argv:print(json.dumps(placements,indent=2));sys.exit()
for i,s in enumerate(placements):
    stem=f"{i:02d}-{s['name']}";out=V/(stem+'-final.wav')
    af=f"atempo={s['speed']},highpass=f=75,lowpass=f=12500,loudnorm=I=-18:TP=-3:LRA=7,aresample={SR}"
    run(['-i',str(V/(stem+'-trim.wav')),'-af',af,'-ac','1',str(out)],'voiceover/process.log')
    x=readwav(out);fade=min(384,len(x)//4);x[:fade]*=np.linspace(0,1,fade);x[-fade:]*=np.linspace(1,0,fade)
    k=round(s['start']*SR);track[k:k+len(x)]+=x;s['spoken_end']=s['start']+len(x)/SR
writewav(V/'narration.wav',track)
(V/'placement.json').write_text(json.dumps(placements,indent=2))
def stamp(t):
    ms=round(t*1000);h,ms=divmod(ms,3600000);m,ms=divmod(ms,60000);ss,ms=divmod(ms,1000);return f'{h:02}:{m:02}:{ss:02},{ms:03}'
subs=[]
for i,s in enumerate(placements):
    words=s['text'].split();lines=[];line=''
    for word in words:
        if len(line)+len(word)>65:lines.append(line);line=word
        else:line=(line+' '+word).strip()
    if line:lines.append(line)
    subs.append(f"{i+1}\n{stamp(s['start'])} --> {stamp(s['spoken_end'])}\n"+'\n'.join(lines)+'\n')
(R/'SERAPH-Cinematic.srt').write_text('\n'.join(subs),encoding='utf-8')
(R/'Narration.txt').write_text('\n\n'.join(f"{s['start']:.2f}s — {s['name']}\n{s['text']}" for s in placements),encoding='utf-8')
# Original, restrained editorial transitions layered beneath the licensed score.
fx=np.zeros_like(track);rng=np.random.default_rng(802)
for when in [3.433333,6.866667,22.866667,36.566667,76.566667]:
    t=np.arange(round(.85*SR))/SR
    bass=np.sin(2*np.pi*(42*t+28*.12*(1-np.exp(-t/.12))))*np.exp(-t*6)*.065
    bass*=np.minimum(t/.008,1)
    k=round(when*SR);fx[k:k+len(bass)]+=bass
    n=round(.42*SR);noise=rng.normal(0,1,n);noise=sosfilt(butter(2,[1000,6500],fs=SR,btype='band',output='sos'),noise)
    env=np.sin(np.linspace(0,np.pi/2,n))**3;noise*=env*.025;noise[-180:]*=np.linspace(1,0,180)
    k=round((when-.42)*SR);fx[k:k+n]+=noise
writewav(R/'assets/transition-sound-design.wav',fx)
graph=(f'[0:a]atrim=start=0.940408:duration={duration},asetpts=PTS-STARTPTS,afade=t=in:d=0.7,afade=t=out:st={duration-1.7}:d=1.7,volume=.48[music];'
       '[1:a]asplit=2[voice][key];[music][key]sidechaincompress=threshold=.045:ratio=4:attack=15:release=450:knee=3[bed];'
       '[bed][voice][2:a]amix=inputs=3:normalize=0,alimiter=limit=.89:level=0,aresample=48000[mix]')
run(['-i',str(R/'assets/close-up-michael-ramir.mp3'),'-i',str(V/'narration.wav'),'-i',str(R/'assets/transition-sound-design.wav'),'-filter_complex',graph,'-map','[mix]','-t',str(duration),'-c:a','pcm_s24le',str(R/'assets/mixed-master.wav')],'mix.log')
res=run(['-i',str(R/'assets/mixed-master.wav'),'-af','loudnorm=I=-16:TP=-1.5:LRA=8:print_format=json','-f','null','-'],'mix-analysis.log')
st=json.loads(re.search(r'\{\s*"input_i".*?\}',res.stderr,re.S).group())
norm=f"loudnorm=I=-16:TP=-1.5:LRA=8:measured_I={st['input_i']}:measured_TP={st['input_tp']}:measured_LRA={st['input_lra']}:measured_thresh={st['input_thresh']}:offset={st['target_offset']}:linear=true"
run(['-i',str(R/'assets/mixed-master.wav'),'-af',norm,'-ar','48000','-c:a','pcm_s24le',str(R/'assets/final-mix.wav')],'final-mix.log')
print('Narration, licensed music and transition sound design ready.',flush=True)
