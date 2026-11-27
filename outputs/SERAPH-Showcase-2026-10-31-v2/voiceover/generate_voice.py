"""Generate narrated media segments; keeps project dependencies untouched."""
from pathlib import Path
import sys,json,asyncio
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'tools'))
import edge_tts
config=json.loads((ROOT/'narration.json').read_text())
async def main():
    voices=await edge_tts.list_voices()
    selected=[v for v in voices if v['ShortName']==config['voice']]
    if not selected:raise RuntimeError('Chosen voice is unavailable')
    (ROOT/'voice-provenance.json').write_text(json.dumps(selected,indent=2))
    (ROOT/'segments').mkdir(exist_ok=True)
    for i,scene in enumerate(config['scenes']):
        media=ROOT/'segments'/f"{i:02d}-{scene['name']}.mp3"
        if media.exists() and media.stat().st_size>1000 and scene['name'] not in sys.argv[1:]:
            print('Existing:',scene['name'],flush=True);continue
        print('Recording:',scene['name'],flush=True)
        communicate=edge_tts.Communicate(scene['text'],config['voice'],rate=config['rate'],pitch=config['pitch'])
        await communicate.save(str(media))
    print('Voice generation complete',flush=True)
asyncio.run(main())
