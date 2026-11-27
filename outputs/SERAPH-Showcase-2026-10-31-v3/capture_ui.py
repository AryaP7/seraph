"""Capture actual C12 UI for media; presentation mode, no data changes."""
from pathlib import Path
import sys,json,time,hashlib
sys.path.insert(0,'C:/Users/Arlop/AppData/Local/Temp/seraph-video-tools')
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parent
manifest=[]
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True,args=['--enable-webgl','--ignore-gpu-blocklist'])
 page=b.new_page(viewport={'width':1280,'height':900},device_scale_factor=2)
 page.goto('http://127.0.0.1:8521',wait_until='domcontentloaded')
 page.wait_for_timeout(8000)
 f=next(f for f in page.frames if '/component/' in f.url)
 def shot(name,loc):
  path=ROOT/'captures'/f'{name}.png'
  loc.screenshot(path=str(path),timeout=20000)
  manifest.append({'name':name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'time_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'box':loc.bounding_box()})
  print('captured',name,flush=True)
 def textdump(name):
  (ROOT/'captures'/f'{name}.txt').write_text(f.locator('body').inner_text(),encoding='utf8')
 f.locator('[data-ws="lab"]').click()
 f.locator('#sw-present').click()
 page.wait_for_timeout(1200)
 for sec in ['spectrum','evolution','correlation','hamilton','hawkes']:
  f.locator(f'.sw-rail [data-sec="{sec}"]').click()
  page.wait_for_timeout(600)
  textdump(sec)
  shot(sec+'-full',f.locator('.sw-lab-main'))
  for i,loc in enumerate(f.locator('.sw-lab-main .sw-panel').all()):
   if i>3:break
   shot(f'{sec}-panel-{i}',loc)
 f.locator('#sw-close').click()
 for view in ['overview','pillars','warning','evaluation']:
  f.locator(f'nav [data-view="{view}"]').click()
  page.wait_for_timeout(600)
  textdump(view)
  shot(view,f.locator('#viewPillars' if view=='pillars' else '#extra-content'))
 f.locator('[data-ws="command"]').click()
 page.wait_for_timeout(1500)
 textdump('command')
 shot('globe',f.locator('#sw-root'))
 print('command buttons',f.locator('#sw-root button').evaluate_all('(els)=>els.map(e=>({text:e.innerText,id:e.id,ds:{...e.dataset}}))'),flush=True)
 (ROOT/'capture-manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')
 b.close()
