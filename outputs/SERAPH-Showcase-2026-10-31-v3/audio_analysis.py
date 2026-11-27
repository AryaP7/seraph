from pathlib import Path
import subprocess,json
import numpy as np
from scipy.signal import find_peaks
R=Path(__file__).resolve().parent
p=subprocess.run(['C:/Program Files/ShareX/ffmpeg.exe','-v','error','-i',str(R/'assets/close-up-michael-ramir.mp3'),'-ar','8000','-ac','1','-f','f32le','-'],capture_output=True)
a=np.frombuffer(p.stdout,dtype='<f4'); hop=80
energy=np.sqrt(np.mean(a[:len(a)//hop*hop].reshape(-1,hop)**2,axis=1))
onset=np.maximum(0,np.diff(energy));corr=np.correlate(onset,onset,'full')[len(onset)-1:]
lag=np.argmax(corr[40:76])+40
peaks,_=find_peaks(onset,distance=int(lag*.8),prominence=.025)
print('tempo',6000/lag,'peaks',peaks[:50]/100)
(R/'audio-beats.json').write_text(json.dumps({'estimated_bpm':6000/lag,'onsets_seconds':(peaks/100).tolist()},indent=2))
