from PIL import Image
from pathlib import Path
import numpy as np
R=Path(__file__).resolve().parent
for name in ['overview','warning','evaluation','hamilton-full','hawkes-full']:
 im=Image.open(R/'captures'/f'{name}.png').convert('RGB');a=np.array(im)
 rows=np.where((a.mean(axis=1)>240).all(axis=1))[0];end=int(rows[0]) if len(rows) else im.height
 im.crop((0,0,im.width,end)).save(R/'qc'/f'{name}-visible.png')
 print(name,end)
