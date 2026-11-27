"""Synthesize generic narration for the C12 media walkthrough, not an impersonation."""
from pathlib import Path
import sys,asyncio,json
sys.path.insert(0,'C:/Users/Arlop/AppData/Local/Temp/seraph-narration-tools')
import edge_tts
R=Path(__file__).resolve().parent
VOICE='en-GB-RyanNeural'
async def main():
 for i,row in enumerate(json.loads((R/'script.json').read_text())):
  path=R/'clips'/f'{i:02d}-{row["scene"]}.mp3'
  if path.exists() and path.stat().st_size>1000:continue
  speak=edge_tts.Communicate(row['text'],VOICE,rate='+8%',pitch='-2Hz')
  sub=edge_tts.SubMaker()
  with path.open('wb') as f:
   async for chunk in speak.stream():
    if chunk['type']=='audio':f.write(chunk['data'])
    elif chunk['type'] in ['WordBoundary','SentenceBoundary']:sub.feed(chunk)
  (R/'clips'/f'{i:02d}-{row["scene"]}.srt').write_text(sub.get_srt(),encoding='utf8')
  print('Generated',row['scene'],path.stat().st_size,flush=True)
asyncio.run(main())
