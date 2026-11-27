"""Record real rotating command-centre UI frames; timing retained in manifest."""
from pathlib import Path
import sys,json,time
sys.path.insert(0,'C:/Users/Arlop/AppData/Local/Temp/seraph-video-tools')
from playwright.sync_api import sync_playwright
R=Path(__file__).resolve().parent;D=R/'captures/globe-motion';D.mkdir(exist_ok=True)
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True)
 page=b.new_page(viewport={'width':1280,'height':720},device_scale_factor=1.5)
 page.goto('http://127.0.0.1:8521',wait_until='domcontentloaded');page.wait_for_timeout(7000)
 page.locator('iframe').first.wait_for(timeout=90000)
 f=next(f for f in page.frames if '/component/' in f.url)
 f.locator('[data-ws="command"]').wait_for(timeout=60000)
 f.locator('[data-ws="command"]').click();f.locator('#sw-present').click();page.wait_for_timeout(1000)
 box=f.locator('#sw-root').bounding_box();start=time.perf_counter();times=[]
 for i in range(120):
  times.append(time.perf_counter()-start)
  page.screenshot(path=str(D/f'{i:04d}.jpg'),type='jpeg',quality=95,clip=box)
  if i%30==0:print('globe frames',i,flush=True)
 (R/'globe-motion-timing.json').write_text(json.dumps(times))
 b.close()
