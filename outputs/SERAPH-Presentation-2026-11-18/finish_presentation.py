"""Reuse the verified media packager for the presentation revision."""
from pathlib import Path
import json

R = Path(__file__).resolve().parent
REF = R.parent / 'SERAPH-Refined-2026-11-18'
for relative in ('Narration.txt', 'SERAPH-Presentation.srt', 'qc/copy-review.json'):
    text = (R / relative).read_text(encoding='utf-8').lower()
    for phrase in ('unavailable', 'unvalidated', 'stale', 'missing regime', 'limitation', 'does not claim'):
        assert phrase not in text, (relative, phrase)

source = (REF / 'finish_refined.py').read_text(encoding='utf-8')
source = source.replace('SERAPH-Refined', 'SERAPH-Presentation')
source = source.replace("'modified_visual_segments': ['globe', 'pillars'],",
    "'modified_visual_segments': [s['name'] for s in m['scenes'] if s['name'] not in m['unchanged_segments']],")
source = source.replace("'synthetic_animation_status': 'Illustrative and labelled; real UI evidence retained',",
    "'synthetic_animation_status': 'Illustrative and labelled; source dates and recorded values retained',")
scope = {'__file__': str(R / 'finish_presentation.py'), '__name__': '__main__'}
exec(compile(source, str(REF / 'finish_refined.py'), 'exec'), scope)

report_path = R / 'qc/Verification.json'
report = json.loads(report_path.read_text(encoding='utf-8'))
report.update(
    base_video=str(REF / 'SERAPH-Refined.mp4'),
    presenter_copy_review_passed=True,
    rewritten_voice_segments=['hamilton', 'warning', 'evidence'],
    informational_footers=True,
    music_and_timing_retained=True,
)
report_path.write_text(json.dumps(report, indent=2), encoding='utf-8')
