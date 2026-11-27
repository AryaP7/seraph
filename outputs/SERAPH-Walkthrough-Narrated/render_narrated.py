"""C12 walkthrough media edit: synchronize narration, duck music, export edit stems."""
from pathlib import Path
import subprocess,json,math,wave,re,csv,textwrap,hashlib
import numpy as np
R=Path(__file__).resolve().parent
SRC=R.parent/'SERAPH-Showcase-2026-10-31-v3'
FF='C:/Program Files/ShareX/ffmpeg.exe'
FPS=30;SR=48000
E=R/'editing';Q=R/'qc'
for p in (E,Q):p.mkdir(exist_ok=True)

def run(args,log):
 if '--resume' in __import__('sys').argv and log in ['voice-master.log','visuals-render.log'] and Path(args[-1]).exists():return
 with (Q/log).open('w',encoding='utf8') as f:
  p=subprocess.run([FF,'-hide_banner','-y',*map(str,args)],stdout=f,stderr=subprocess.STDOUT)
 if p.returncode:raise RuntimeError(f'FFmpeg failed: {log}')
def decode(path):
 p=subprocess.run([FF,'-v','error','-i',str(path),'-af','atempo=1.06','-ar',str(SR),'-ac','1','-f','f32le','-'],capture_output=True)
 if p.returncode:raise RuntimeError(p.stderr.decode())
 return np.frombuffer(p.stdout,dtype='<f4').copy()
def wav(path,arr):
 with wave.open(str(path),'wb') as f:
  f.setnchannels(1 if arr.ndim==1 else arr.shape[1]);f.setsampwidth(2);f.setframerate(SR)
  f.writeframes((np.clip(arr,-1,1)*32767).astype('<i2').tobytes())
def stamp(s):
 m=round(s*1000);h,m=divmod(m,3600000);mi,m=divmod(m,60000);ss,m=divmod(m,1000)
 return f'{h:02}:{mi:02}:{ss:02},{m:03}'
def seconds(st):
 h,m,s=st.replace(',','.').split(':');return int(h)*3600+int(m)*60+float(s)

script=json.loads((R/'narration/script.json').read_text())
original=json.loads((SRC/'edit-manifest.json').read_text())
scenes=[];cursor=0;clips=[]
for i,(row,old) in enumerate(zip(script,original['scenes'])):
 assert row['scene']==old['name']
 path=R/'narration/clips'/f'{i:02d}-{row["scene"]}.mp3';a=decode(path);clips.append(a)
 length=len(a)/SR
 # Allow the page to settle, then leave breathing space before the next page.
 voice_offset=.43 if i else .40
 required=voice_offset+length+(.85 if i==len(script)-1 else .32)
 frames=max(old['end_frame']-old['start_frame'],math.ceil(required*FPS))
 s=dict(**row,index=i,start_frame=cursor,end_frame=cursor+frames,old_start_frame=old['start_frame'],old_end_frame=old['end_frame'],voice_start=cursor/FPS+voice_offset,voice_duration=length,voice_end=cursor/FPS+voice_offset+length,frames=frames)
 scenes.append(s);cursor+=frames
TOTAL=cursor/FPS
assert 60<=TOTAL<=90,TOTAL
print('Timeline',TOTAL,'seconds',flush=True)
for s in scenes:print(s['scene'],round(s['voice_start'],3),round(s['voice_end'],3),flush=True)
voice=np.zeros(round(TOTAL*SR),dtype=np.float32)
for s,a in zip(scenes,clips):
 start=round(s['voice_start']*SR);voice[start:start+len(a)]+=a
 assert s['voice_end']<s['end_frame']/FPS
wav(Q/'voice-unprocessed.wav',voice)
# Normalize voice for stereo delivery; music is mixed separately at low level.
run(['-i',Q/'voice-unprocessed.wav','-af','highpass=f=70,pan=stereo|c0=c0|c1=c0,loudnorm=I=-17:TP=-2.5:LRA=7,aresample=48000','-c:a','pcm_s24le',E/'Voiceover.wav'],'voice-master.log')

# Re-time the existing edit per scene. Pixels, framing and page transitions are preserved.
# No need to recapture or modify the application.
branches=''.join(f'[b{i}]' for i in range(len(scenes)))
g=[f'[0:v]split={len(scenes)}{branches}']
for i,s in enumerate(scenes):
 ratio=s['frames']/(s['old_end_frame']-s['old_start_frame'])
 g.append(f'[b{i}]trim=start_frame={s["old_start_frame"]}:end_frame={s["old_end_frame"]},setpts={ratio:.12f}*(PTS-STARTPTS),fps=30,tpad=stop_mode=clone:stop_duration=0.1,trim=end_frame={s["frames"]},setpts=PTS-STARTPTS[v{i}]')
g.append(''.join(f'[v{i}]' for i in range(len(scenes)))+f'concat=n={len(scenes)}:v=1:a=0,format=yuv420p[v]')
run(['-i',SRC/'SERAPH-Showcase-Remastered.mp4','-filter_complex_threads','2','-filter_complex',';'.join(g),'-map','[v]','-an','-c:v','libx264','-preset','fast','-crf','16','-threads','4','-r','30','-frames:v',cursor,'-movflags','+faststart',E/'SERAPH-Visuals.mp4'],'visuals-render.log')
print('Visuals retimed',flush=True)

# Same score, substantially reduced, with additional smooth ducking during speech.
g=(f'[0:a]atrim=duration={TOTAL},asetpts=PTS-STARTPTS,afade=t=in:d=0.6,afade=t=out:st={TOTAL-3}:d=3,loudnorm=I=-17:TP=-2:LRA=9,aresample=48000,volume=0.25[m];'
 '[m][1:a]sidechaincompress=threshold=0.025:ratio=5:attack=15:release=550:knee=4:makeup=1:link=average:level_sc=1[bg]')
run(['-ss','0.143','-i',SRC/'assets/close-up-michael-ramir.mp3','-i',E/'Voiceover.wav','-filter_complex',g,'-map','[bg]','-t',TOTAL,'-c:a','pcm_s24le','-ar',SR,E/'Background-Music.wav'],'music-duck.log')

# Generate sentence captions aligned to the synthesized speech, not merely the scene.
subs=[]
for s in scenes:
 f=R/'narration/clips'/f'{s["index"]:02d}-{s["scene"]}.srt'
 for block in f.read_text(encoding='utf8').strip().split('\n\n'):
  lines=block.splitlines()
  if len(lines)<3:continue
  a,b=[seconds(t)/1.06 for t in lines[1].split(' --> ')]
  subs.append([s['voice_start']+a,min(s['voice_start']+b,s['voice_end']),' '.join(lines[2:])])
for i,s in enumerate(subs[:-1]):s[1]=min(s[1],subs[i+1][0]-.01)
srt='\n\n'.join(f'{i+1}\n{stamp(a)} --> {stamp(b)}\n'+textwrap.fill(t,width=74) for i,(a,b,t) in enumerate(subs))+'\n'
(R/'SERAPH-Narrated.srt').write_text(srt,encoding='utf8')
(E/'SERAPH-Narrated.srt').write_text(srt,encoding='utf8')

mix='[1:a][2:a]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.841395:level=false:latency=true,aresample=48000[a]'
run(['-i',E/'SERAPH-Visuals.mp4','-i',E/'Voiceover.wav','-i',E/'Background-Music.wav','-i',R/'SERAPH-Narrated.srt','-filter_complex',mix,'-map','0:v','-map','[a]','-map','3:0','-c:v','copy','-c:a','aac','-b:a','256k','-ar',SR,'-c:s','mov_text','-disposition:s:0','0','-metadata:s:s:0','language=eng','-metadata:s:s:0','title=English narration','-t',TOTAL,'-movflags','+faststart','-metadata','title=SERAPH — Narrated Walkthrough','-metadata','comment=Generated narration: Microsoft en-GB-RyanNeural. Music: Close Up by Michael Ramir C., Mixkit Stock Music Free License.',R/'SERAPH-Narrated.mp4'],'final-mux.log')

with (E/'scene-timing.csv').open('w',newline='',encoding='utf8') as f:
 w=csv.writer(f);w.writerow(['scene','video_start','video_end','voice_start','voice_end','narration'])
 for s in scenes:w.writerow([s['scene'],stamp(s['start_frame']/FPS),stamp(s['end_frame']/FPS),stamp(s['voice_start']),stamp(s['voice_end']),s['text']])
(E/'Narration-Script.txt').write_text('\n\n'.join(f'{stamp(s["voice_start"])}  {s["scene"].upper()}\n{s["text"]}' for s in scenes),encoding='utf8')
(R/'narrated-manifest.json').write_text(json.dumps(dict(duration_seconds=TOTAL,fps=FPS,voice='en-GB-RyanNeural',voice_rate='+8%',voice_pitch='-2Hz',post_tempo=1.06,generated_voice=True,music_base_reduction_db=-12.0412,additional_speech_ducking=True,scenes=scenes),indent=2),encoding='utf8')
print('COMPLETE',TOTAL,flush=True)
