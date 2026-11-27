from pathlib import Path
import sys, json
sys.path.insert(0, 'C:/Users/Arlop/AppData/Local/Temp/seraph-video-tools')
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parent
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge', headless=True, args=['--enable-webgl','--ignore-gpu-blocklist'])
 page=b.new_page(viewport={'width':1440,'height':900},device_scale_factor=2)
 page.goto('http://127.0.0.1:8521',wait_until='domcontentloaded')
 page.wait_for_timeout(12000)
 print('FRAMES',[(f.name,f.url) for f in page.frames])
 for i,f in enumerate(page.frames):
  (ROOT/f'frame-{i}.txt').write_text(f.locator('body').inner_text(),encoding='utf8')
 page.screenshot(path=str(ROOT/'qc'/'browser-initial.png'))
 b.close()
