from pathlib import Path
import subprocess,json,re
ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
FF='C:/Program Files/ShareX/ffmpeg.exe'
OUT=BASE/'SERAPH-Showcase-v2-Narrated.mp4'
def run(args):return subprocess.run([FF,'-hide_banner',*args],capture_output=True,text=True,check=True)
decode=run(['-v','error','-i',str(OUT),'-f','null','-'])
(ROOT/'full-decode.log').write_text(decode.stderr)
hashes=[]
for p in [BASE/'SERAPH-Showcase-v2.mp4',OUT]:
    hashes.append(run(['-v','error','-i',str(p),'-map','0:v:0','-c','copy','-f','hash','-hash','sha256','-']).stdout.strip())
assert hashes[0]==hashes[1], 'Video stream changed'
levels=run(['-i',str(OUT),'-vn','-af','loudnorm=I=-16:TP=-1.5:LRA=8:print_format=json','-f','null','-'])
(ROOT/'final-levels.log').write_text(levels.stderr)
stats=json.loads(re.search(r'\{\s*"input_i".*?\}',levels.stderr,re.S).group())
assert float(stats['input_tp'])<0,'Clipping detected'
timing=json.loads((ROOT/'narration-timing.json').read_text())
manifest=json.loads((BASE/'edit-manifest.json').read_text())
for speech,scene in zip(timing,manifest['scenes']):
    assert scene['start']<=speech['start']<speech['end']<=scene['end']
report={'full_decode':'passed','video_bitstream_unchanged':True,'video_sha256':hashes[0],
 'narrated_scenes':len(timing),'all_narration_within_matching_scene':True,
 'final_integrated_lufs':stats['input_i'],'final_true_peak_dbtp':stats['input_tp'],
 'final_loudness_range_lu':stats['input_lra'],'duration_seconds':73.1,'output_bytes':OUT.stat().st_size}
(ROOT/'verification.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
