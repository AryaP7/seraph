from pathlib import Path
import numpy as np,subprocess,wave,json
from scipy.signal import stft,find_peaks,correlate
R=Path(__file__).resolve().parent;FF='C:/Program Files/ShareX/ffmpeg.exe'
subprocess.run([FF,'-v','error','-y','-i',str(R/'assets/elegant-technology-penguinmusic.mp3'),'-ar','22050','-ac','1','-c:a','pcm_s16le',str(R/'assets/music-analysis.wav')],check=True)
with wave.open(str(R/'assets/music-analysis.wav')) as f:x=np.frombuffer(f.readframes(f.getnframes()),dtype='<i2').astype(float)/32768
fr,tt,z=stft(x,22050,nperseg=1024,noverlap=768)
mag=np.abs(z);flux=np.maximum(0,np.diff(mag,axis=1)).sum(axis=0)
flux=np.maximum(0,flux-np.median(flux));ac=correlate(flux,flux,mode='full',method='fft')[len(flux)-1:]
rate=22050/256;lo,hi=round(60*rate/160),round(60*rate/80)
peaks,_=find_peaks(ac[lo:hi]);peaks=sorted(peaks+lo,key=lambda p:ac[p],reverse=True)[:4]
report={'tempo_candidates_bpm':[round(60*rate/p,2) for p in peaks],
        'rms_by_10s':[round(float(20*np.log10(np.sqrt(np.mean(x[i:i+220500]**2))+1e-10)),2) for i in range(0,len(x),220500)]}
(R/'qc/music-analysis.json').write_text(json.dumps(report,indent=2));print(report)
