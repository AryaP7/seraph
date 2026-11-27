"""Media-only preparation: export captured UI SVGs and analyse soundtrack beats."""
from pathlib import Path
import json, wave, re
import xml.etree.ElementTree as ET
import numpy as np
from scipy.signal import stft, find_peaks, correlate

ROOT=Path(__file__).resolve().parent
for path in (ROOT/'captures').glob('*-vectors.json'):
    for i,row in enumerate(json.loads(path.read_text(encoding='utf-8'))):
        svg=ET.fromstring(row['html'])
        for element,style in zip(svg.iter(),row['styles']):
            # Preserve original colour alpha; computed DOM colour exports omit it.
            style=dict(style)
            for key in ('fill','stroke'):
                if element.get(key) and 'var(' not in element.get(key):
                    style[key]=element.get(key)
                value=style.get(key,'')
                if re.fullmatch(r'#[0-9a-fA-F]{8}',value):
                    style[key]=value[:7]
                    style[key+'-opacity']=str(int(value[7:9],16)/255)
                elif value.startswith('rgba('):
                    parts=value[5:-1].split(',')
                    style[key]='rgb('+','.join(parts[:3])+')'
                    style[key+'-opacity']=parts[3]
            style['font-family']='Segoe UI'
            element.set('style',';'.join(f'{k}:{v}' for k,v in style.items()))
        svg.set('xmlns','http://www.w3.org/2000/svg')
        (ROOT/'assets'/f'{path.stem}-{i}.svg').write_bytes(ET.tostring(svg))
with wave.open(str(ROOT/'assets/beat-analysis.wav')) as f:
    sr=f.getframerate(); x=np.frombuffer(f.readframes(f.getnframes()),dtype='<i2').astype(float)/32768
freq,t,z=stft(x,sr,nperseg=1024,noverlap=768)
energy=np.abs(z)
flux=np.maximum(0,np.diff(energy,axis=1)).sum(axis=0)
acf=correlate(flux-flux.mean(),flux-flux.mean(),mode='full')[len(flux)-1:]
step=256/sr
lo=int(60/145/step); hi=int(60/85/step)
lag=lo+np.argmax(acf[lo:hi]); bpm=60/(lag*step)
peaks,_=find_peaks(flux,distance=int(.22/step),prominence=np.percentile(flux,75)*.45)
times=t[1:][peaks]
report={'estimated_bpm':float(bpm),'duration':len(x)/sr,'onsets':times.tolist()}
(ROOT/'assets/beat-analysis.json').write_text(json.dumps(report,indent=2))
print(json.dumps({'estimated_bpm':bpm,'duration':len(x)/sr,'first_onsets':times[:30].tolist()}))
