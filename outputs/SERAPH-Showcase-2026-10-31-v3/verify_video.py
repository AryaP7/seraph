"""Verify the finished media: decode, duration, loudness, transitions, hashes."""
from pathlib import Path
import subprocess,json,re,hashlib
import numpy as np
from PIL import Image,ImageDraw,ImageOps
R=Path(__file__).resolve().parent;F='C:/Program Files/ShareX/ffmpeg.exe';V=R/'SERAPH-Showcase-Remastered.mp4'
m=json.loads((R/'edit-manifest.json').read_text());dur=m['duration_seconds']
def ff(args):
 p=subprocess.run([F,'-hide_banner',*args],capture_output=True,text=True)
 return p
p=ff(['-i',str(V),'-af','ebur128=peak=true','-f','null','-'])
(R/'qc/full-decode-audio.log').write_text(p.stderr,encoding='utf8')
assert p.returncode==0,p.stderr[-1000:]
summary=p.stderr[p.stderr.rfind('Summary:'):]
print(summary,flush=True)
assert '1920x1080' in p.stderr and '30 fps' in p.stderr
match=re.search(r'Duration: (\d+):(\d+):([\d.]+)',p.stderr)
actual=int(match[1])*3600+int(match[2])*60+float(match[3])
assert abs(actual-dur)<.08,(actual,dur)
peak=float(re.search(r'Peak:\s*([-\d.]+) dBFS',summary)[1]);assert peak<-.5,peak
frames=sorted((R/'qc').glob('final-*.png'))
assert len(frames)==len(m['scenes'])
contact=Image.new('RGB',(1920,1440),'#171717')
for i,path in enumerate(frames):
 im=Image.open(path).convert('RGB')
 assert im.size==(1920,1080)
 assert np.array(im).mean()>6,(path.name,'nearly blank')
 contact.paste(im.resize((640,360),Image.Resampling.LANCZOS),((i%3)*640,(i//3)*360))
contact.save(R/'qc/final-contact-sheet.jpg',quality=94)
# Inspect the first page transition in three adjacent phases.
cut=m['scenes'][2]['start_frame']/30
for i,t in enumerate([cut-.1,cut+.16,cut+.4]):
 p=ff(['-y','-ss',str(t),'-i',str(V),'-frames:v','1',str(R/'qc'/f'transition-{i}.png')]);assert p.returncode==0
hashes={str(p.relative_to(R)):hashlib.sha256(p.read_bytes()).hexdigest() for folder in ['captures','assets'] for p in (R/folder).rglob('*') if p.is_file() and p.suffix.lower() in ['.png','.jpg','.mp3']}
(R/'source-hashes.json').write_text(json.dumps(hashes,indent=2))
report={'file':V.name,'duration_seconds':actual,'resolution':[1920,1080],'fps':30,'full_decode':'passed','audio_true_peak_dbfs':peak,'audio_summary':summary,'representative_frames':len(frames),'no_still_upscaling':all(p['scale']<=1.01 for p in m['placement_checks']),'source_inputs_hashed':len(hashes),'video_sha256':hashlib.sha256(V.read_bytes()).hexdigest(),'size_bytes':V.stat().st_size}
(R/'qc/verification.json').write_text(json.dumps(report,indent=2),encoding='utf8')
print(json.dumps(report,indent=2),flush=True)
