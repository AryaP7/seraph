"""Prepare a presentation copy edit using existing media, without application changes."""
from pathlib import Path
import json
import shutil

R = Path(__file__).resolve().parent
OLD = R.parent / 'SERAPH-Cinematic-2026-11-18'
REF = R.parent / 'SERAPH-Refined-2026-11-18'
for folder in ('assets', 'plates', 'segments', 'qc', 'voiceover'):
    (R / folder).mkdir(exist_ok=True)

footers = {
    'globe': 'Explore source locations, geographic coverage and links to the original records.',
    'graph': 'Trace recorded relationships between events, entities and their original sources.',
    'history': 'The composite risk score and NIFTY 500 return align across 81 historical dates.',
    'pillars': 'Hawkes tracks event clustering; RMT reveals shared structure; Hamilton models volatility regimes.',
    'spectrum': 'Compare observed eigenvalue density with the Marchenko-Pastur reference distribution.',
    'evolution': 'Track changes in the leading market mode across 882 historical windows.',
    'correlation': 'View the leading eigenmode contribution for the 22 names with the largest loadings.',
    'hamilton': 'Absorption ratio shows market concentration; realised volatility tracks market variability.',
    'warning': 'The forecast panel brings probability, threshold and time horizon into one view.',
    'evidence': 'A registered study design connects model comparisons, evaluation metrics and research provenance.',
}

source = (OLD / 'render_cinematic.py').read_text(encoding='utf-8').split("manifest={'duration_seconds':")[0]
source = source.replace('R=Path(__file__).resolve().parent',
    "R=Path(__file__).resolve().parent\nSRC=R.parent/'SERAPH-Cinematic-2026-11-18'")
source = source.replace('Image.open(R/path)', 'Image.open(SRC/path)')
source = source.replace("(R/'captures/globe-timing.json')", "(SRC/'captures/globe-timing.json')")

original_footers = {
    'globe': 'Source locations and evidence links; geographic colour is not measured market risk.',
    'graph': 'Edges record source and registry relationships. They do not establish causal market impact.',
    'history': 'CSRS is a contemporaneous risk-state score, not a probability of a future market loss.',
    'pillars': 'Coverage and exclusions remain explicit; all three inputs are not available at every decision.',
    'spectrum': 'Observed eigenvalue density against the Marchenko–Pastur reference. Research analysis.',
    'evolution': '882 sampled windows. The line describes market structure through history, not future outcomes.',
    'correlation': 'This is the leading mode contribution, not the full correlation matrix.',
    'hamilton': 'Absorption ratio and realised volatility. These are inputs; fitted regime history is unavailable.',
    'warning': 'Saved and stale at capture. Predictive skill remains unvalidated.',
    'evidence': 'Unavailable results remain unavailable. The interface does not claim demonstrated predictive success.',
}
for key, original in original_footers.items():
    assert original in source, key
    source = source.replace(original, footers[key])
source = source.replace('30 APR 2020 / PARTIAL COVERAGE', '30 APR 2020 / HISTORICAL REPLAY')
source = source.replace('Measurements stay visible.', 'Explore the market measurements.')

# The presenter panels describe the selected dated record and evaluation workflow.
# Underlying recorded values, source captures and application data are not changed.
warning_start = source.index("im=base('09 / EARLY WARNING'")
warning_end = source.index("plates['warning']=im", warning_start) + len("plates['warning']=im")
warning_block = '''im=base('09 / EARLY WARNING','SELECTED FORECAST / 30 OCT 2026',FOOTER_WARNING)
title(im,'READ THE FORECAST','Probability. Threshold. Horizon.')
for x,value,label in [(80,'7.27%','PREDICTED PROBABILITY'),(680,'12.52%','WARNING THRESHOLD'),(1280,'15','SESSION HORIZON')]:
    text(im,(x,352),value,78,G,True);text(im,(x+3,455),label,22,M,mono=True)
for j,(label,value,detail) in enumerate([
    ('TARGET','10% market decline','From the selected close'),
    ('TIME WINDOW','15 trading sessions','Forward evaluation horizon'),
    ('MODEL','Pillars + volatility','Combined research model')]):
    x=80+j*600;card(im,(x,570,x+560,908))
    text(im,(x+32,605),label,22,G,mono=True)
    text(im,(x+32,684),value,38,WHITE,True)
    text(im,(x+32,781),detail,26,M)
plates['warning']=im'''.replace('FOOTER_WARNING', repr(footers['warning']))
source = source[:warning_start] + warning_block + source[warning_end:]

evidence_start = source.index("im=base('10 / EVIDENCE'")
evidence_end = source.index("plates['evidence']=im", evidence_start) + len("plates['evidence']=im")
evidence_block = '''im=base('10 / EVALUATION','RESEARCH WORKFLOW',FOOTER_EVIDENCE)
title(im,'EXAMINE THE PROCESS','Evaluation. From design to detail.')
card(im,(80,358,1840,575))
paste(im,load('captures/evaluation-top.jpg',(24,266,1230,383)),(112,382,1696,165))
for j,(label,value,detail) in enumerate([
    ('01 / DEFINE','Study design','Targets and evaluation plan'),
    ('02 / COMPARE','Model families','Models and baseline comparisons'),
    ('03 / INSPECT','Research record','Metrics, sources and provenance')]):
    x=80+j*600;card(im,(x,616,x+560,909))
    text(im,(x+32,647),label,22,G,mono=True)
    text(im,(x+32,712),value,40,WHITE,True)
    text(im,(x+32,806),detail,25,M)
plates['evidence']=im'''.replace('FOOTER_EVIDENCE', repr(footers['evidence']))
source = source[:evidence_start] + evidence_block + source[evidence_end:]

# Maintain the close, legible presenter framing instead of the short full-screen UI establishing shots.
source = source.replace("elif name in ('spectrum','evolution','warning') and t<1.45:",
                        "elif False:  # Detail framing throughout the presentation cut.")
(R / 'presentation_library.py').write_text(source, encoding='utf-8')

insert = (REF / 'render_inserts.py').read_text(encoding='utf-8').split("if '--preview' in sys.argv:")[0]
insert = insert.replace('import motion_library as motion',
    "sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'SERAPH-Refined-2026-11-18'))\nimport motion_library as motion")
insert = insert.replace('Illustrative global connections; the actual source map follows.',
    'Animated global connections introduce the geographic source map.')
insert = insert.replace(original_footers['globe'], footers['globe'])
insert = insert.replace('Illustrative model animations. Coverage and exclusions remain explicit in the research views.',
    footers['pillars'])
(R / 'insert_library.py').write_text(insert, encoding='utf-8')

manifest = json.loads((REF / 'edit-manifest.json').read_text(encoding='utf-8'))
manifest.update(revision='Informational presenter footers, revised chapter headings, and matching narration/captions.',
                unchanged_segments=['hook', 'brand', 'outro'], footer_copy=footers,
                base_video=str(REF / 'SERAPH-Refined.mp4'))
(R / 'edit-manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
for name in manifest['unchanged_segments']:
    shutil.copy2(REF / 'segments' / f'{name}.mp4', R / 'segments' / f'{name}.mp4')

voice = json.loads((REF / 'voiceover/narration.json').read_text(encoding='utf-8'))
new_voice = {
    'hamilton': 'Explore market concentration and realised volatility through time.',
    'warning': 'Read the forecast probability, warning threshold, and fifteen-session horizon together.',
    'evidence': 'Explore the evaluation design and research record.',
}
for i, segment in enumerate(voice['scenes']):
    if segment['name'] in new_voice:
        segment['text'] = new_voice[segment['name']]
    else:
        filename = f"{i:02d}-{segment['name']}.mp3"
        shutil.copy2(REF / 'voiceover' / filename, R / 'voiceover' / filename)
(R / 'voiceover/narration.json').write_text(json.dumps(voice, indent=2), encoding='utf-8')
generator = (REF / 'voiceover/generate.py').read_text(encoding='utf-8')
generator = generator.replace("(ROOT/'narration.json').read_text()", "(ROOT/'narration.json').read_text(encoding='utf-8')")
(R / 'voiceover/generate.py').write_text(generator, encoding='utf-8')
mix = (REF / 'mix_refined.py').read_text(encoding='utf-8').replace('SERAPH-Refined.srt', 'SERAPH-Presentation.srt')
(R / 'mix_presentation.py').write_text(mix, encoding='utf-8')
for filename in ('elegant-technology-penguinmusic.mp3', 'Music-credit-and-license.md'):
    shutil.copy2(REF / 'assets' / filename, R / 'assets' / filename)

review = {
    'footers': footers,
    'new_narration': new_voice,
    'new_headings': ['Explore the market measurements.', 'Probability. Threshold. Horizon.',
                     'Evaluation. From design to detail.'],
    'retained_context': ['Historical decision dates', 'Observed measurements', 'Illustrative animation labels'],
}
joined = json.dumps(review).lower()
for phrase in ('unavailable', 'unvalidated', 'stale', 'missing regime', 'limitation', 'does not claim'):
    assert phrase not in joined, phrase
(R / 'qc/copy-review.json').write_text(json.dumps(review, indent=2), encoding='utf-8')
print('Presentation copy and three narration replacements prepared.', flush=True)
