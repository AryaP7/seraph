"""Media verification: complete decode, timing, foreground level, picture identity."""
from pathlib import Path
import subprocess,json,re,hashlib,zipfile,shutil
import numpy as np
R=Path(__file__).resolve().parent;E=R/'editing';Q=R/'qc';FF='C:/Program Files/ShareX/ffmpeg.exe'
def call(args):return subprocess.run([FF,'-hide_banner',*map(str,args)],capture_output=True)
def read_audio(p):
 r=call(['-v','error','-i',p,'-map','0:a:0','-ac','1','-ar','16000','-f','f32le','-']);assert r.returncode==0
 return np.frombuffer(r.stdout,dtype='<f4')
m=json.loads((R/'narrated-manifest.json').read_text());V=R/'SERAPH-Narrated.mp4'
r=call(['-i',V,'-af','ebur128=peak=true','-f','null','-']);log=r.stderr.decode(errors='replace');(Q/'full-decode.log').write_text(log)
assert r.returncode==0
summary=log[log.rfind('Summary:'):]
peak=float(re.search(r'Peak:\s*([-\d.]+)',summary)[1]);assert peak<-.3
assert '1920x1080' in log and '30 fps' in log
match=re.search(r'Duration: (\d+):(\d+):([\d.]+)',log);duration=int(match[1])*3600+int(match[2])*60+float(match[3])
assert abs(duration-m['duration_seconds'])<.08
voice=read_audio(E/'Voiceover.wav');music=read_audio(E/'Background-Music.wav');assert abs(len(voice)-len(music))<=500
n=min(len(voice),len(music));voice=voice[:n];music=music[:n]
active=np.abs(voice)>.025
snr=20*np.log10(np.sqrt(np.mean(voice[active]**2))/np.sqrt(np.mean(music[active]**2)))
assert snr>12,snr
for s in m['scenes']:
 assert s['voice_start']>=s['start_frame']/30
 assert s['voice_end']<=s['end_frame']/30-.25
 start=int(s['voice_start']*16000);end=int(s['voice_end']*16000)
 assert np.sqrt(np.mean(voice[start:end]**2))>.02
# Muxing must preserve every frame of the silent edit without another video encode.
hashes=[]
for path in [V,E/'SERAPH-Visuals.mp4']:
 r=call(['-v','error','-i',path,'-map','0:v:0','-c','copy','-f','hash','-']);assert r.returncode==0;hashes.append(r.stdout.decode().strip())
assert hashes[0]==hashes[1]
for index in [0,1,3,7,10]:
 s=m['scenes'][index];t=(s['start_frame']+s['end_frame'])/60
 r=call(['-y','-ss',t,'-i',V,'-frames:v','1',Q/f'scene-{index:02d}.png']);assert r.returncode==0
report=dict(duration_seconds=duration,full_decode='passed',audio_true_peak_dbfs=peak,voice_to_music_active_sample_db=float(snr),voice_cues_within_scenes=True,video_matches_editable_visuals=True,video_sha256=hashlib.sha256(V.read_bytes()).hexdigest(),audio_summary=summary)
(Q/'verification.json').write_text(json.dumps(report,indent=2))
shutil.copyfile(R.parent/'SERAPH-Showcase-2026-10-31-v3/assets/music-license-evidence.txt',E/'Music-License-Evidence.txt')
with zipfile.ZipFile(R/'SERAPH-Editing-Kit.zip','w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
 for p in E.iterdir():
  if p.is_file():z.write(p,p.name)
 z.write(R/'narration/script.json','Narration-Script.json')
print(json.dumps(report,indent=2),flush=True)
print('Editing kit ready',flush=True)
