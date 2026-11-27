from pathlib import Path
import subprocess,wave,json
import numpy as np
ROOT=Path(__file__).resolve().parent
FF='C:/Program Files/ShareX/ffmpeg.exe'
manifest=json.loads((ROOT.parent/'edit-manifest.json').read_text())
report=[]
for i,scene in enumerate(manifest['scenes']):
    p=ROOT/'segments'/f"{i:02d}-{scene['name']}"
    subprocess.run([FF,'-y','-v','error','-i',str(p.with_suffix('.mp3')),'-ac','1','-ar','48000',str(p.with_suffix('.wav'))],check=True)
    with wave.open(str(p.with_suffix('.wav'))) as f:x=np.frombuffer(f.readframes(f.getnframes()),dtype='<i2').copy();sr=f.getframerate()
    # Retain 80 ms of natural room around the audible voice; internal pauses stay.
    ids=np.where(np.abs(x.astype(float))>32768*10**(-47/20))[0]
    a=max(0,ids[0]-int(sr*.08));b=min(len(x),ids[-1]+int(sr*.08))
    trimmed=x[a:b]
    with wave.open(str(p.parent/(p.name+'-trimmed.wav')),'w') as f:f.setnchannels(1);f.setsampwidth(2);f.setframerate(sr);f.writeframes(trimmed.tobytes())
    available=scene['end']-scene['start']-.6
    report.append({'name':scene['name'],'raw_seconds':len(x)/sr,'speech_seconds':len(trimmed)/sr,'available_seconds':available,'required_speed':max(1,len(trimmed)/sr/available)})
(ROOT/'timing-measurement.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
