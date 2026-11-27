from pathlib import Path
import sys,json,asyncio
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parents[1]/'SERAPH-Showcase-2026-10-31-v2/voiceover/tools'))
import edge_tts
config=json.loads((ROOT/'narration.json').read_text(encoding='utf-8'))
async def main():
    for i,s in enumerate(config['scenes']):
        p=ROOT/f"{i:02d}-{s['name']}.mp3"
        if p.exists() and p.stat().st_size>1000 and s['name'] not in sys.argv[1:]:continue
        await edge_tts.Communicate(s['text'],config['voice'],rate=config['rate'],pitch=config['pitch']).save(str(p))
        print(s['name'],flush=True)
asyncio.run(main())
