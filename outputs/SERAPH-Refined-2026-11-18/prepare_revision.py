from pathlib import Path
import json,shutil
R=Path(__file__).resolve().parent
OLD=R.parent/'SERAPH-Cinematic-2026-11-18'
OBS=R.parent/'SERAPH-Observatory-2026-11-18'
original=json.loads((OLD/'edit-manifest.json').read_text(encoding='utf-8'))
scenes=[]
for s in original['scenes']:
    s=dict(s)
    if s['name']=='pillars':s['end']+=6;s['frames']+=180
    elif s['start']>=36.5:s['start']+=6;s['end']+=6
    scenes.append(s)
original.update(duration_seconds=88.3,scenes=scenes,
    revision='Earlier walkthrough retained, with selected Observatory animations integrated into globe and pillar sections.',
    music='Elegant Technology — penguinmusic / Pixabay',
    unchanged_segments=[s['name'] for s in scenes if s['name'] not in ('globe','pillars')])
(R/'edit-manifest.json').write_text(json.dumps(original,indent=2),encoding='utf-8')
for s in scenes:
    if s['name'] not in ('globe','pillars'):shutil.copy2(OLD/'segments'/f"{s['name']}.mp4",R/'segments'/f"{s['name']}.mp4")

oldvoice=json.loads((OLD/'voiceover/narration.json').read_text(encoding='utf-8'))
voice=[]
for s in oldvoice['scenes']:
    s=dict(s)
    if s['name']=='pillars':
        voice.extend([
            {'name':'pillars_intro','start':31.05,'end':32.8,'text':'Three original lenses.'},
            {'name':'hawkes_intro','start':33.08,'end':35.99,'text':'Hawkes. Event clustering.'},
            {'name':'rmt_intro','start':36.3,'end':39.18,'text':'R M T. Shared market structure.'},
            {'name':'hamilton_intro','start':39.5,'end':42.38,'text':'Hamilton. Volatility regimes.'}])
    else:
        if s['start']>36:s['start']+=6;s['end']+=6
        voice.append(s)
cfg={**oldvoice,'scenes':voice}
(R/'voiceover/narration.json').write_text(json.dumps(cfg,indent=2),encoding='utf-8')
lookup={s['name']:i for i,s in enumerate(oldvoice['scenes'])}
for i,s in enumerate(voice):
    if s['name'] in lookup:
        j=lookup[s['name']];shutil.copy2(OLD/'voiceover'/f"{j:02d}-{s['name']}.mp3",R/'voiceover'/f"{i:02d}-{s['name']}.mp3")
shutil.copy2(OLD/'voiceover/generate.py',R/'voiceover/generate.py')
# Reuse the original animation helpers without executing their render/export code.
source=(OBS/'direct_film.py').read_text(encoding='utf-8').split("manifest={'title':")[0]
source=source.replace("R=Path(__file__).resolve().parent","R=Path(__file__).resolve().parent.parent/'SERAPH-Observatory-2026-11-18'")
source=source.replace("for p in ('assets','qc','segments'):(R/p).mkdir(exist_ok=True)",'')
(R/'motion_library.py').write_text(source,encoding='utf-8')
print('Original sequence and narration preserved; two replacement sections prepared.')
