"""High-density detail captures for C12 visual showcase; read-only UI interactions."""
from pathlib import Path
import sys,time,json
sys.path.insert(0,'C:/Users/Arlop/AppData/Local/Temp/seraph-video-tools')
from playwright.sync_api import sync_playwright
R=Path(__file__).resolve().parent
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True)
 page=b.new_page(viewport={'width':1280,'height':1000},device_scale_factor=3)
 page.goto('http://127.0.0.1:8521',wait_until='domcontentloaded');page.wait_for_timeout(7000)
 page.locator('iframe').first.wait_for(timeout=90000)
 f=next(f for f in page.frames if '/component/' in f.url)
 f.locator('[data-ws="command"]').wait_for(timeout=60000)
 f.locator('[data-ws="lab"]').click();f.locator('#sw-present').click()
 for sec,i in [('spectrum',0),('correlation',0),('hawkes',1)]:
  f.locator(f'.sw-rail [data-sec="{sec}"]').click();page.wait_for_timeout(350)
  f.locator('.sw-lab-main .sw-panel').nth(i).screenshot(path=str(R/'captures'/f'{sec}-detail-3x.png'))
  print('detail',sec,flush=True)
 f.locator('#sw-close').click()
 f.locator('[data-ws="command"]').click();page.wait_for_timeout(700)
 f.locator('#sw-present').click()
 f.locator('#sw-root').screenshot(path=str(R/'captures/globe-3x.png'))
 print('detail globe',flush=True)
 b.close()
