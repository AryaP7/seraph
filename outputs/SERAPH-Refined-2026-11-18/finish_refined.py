"""Package and verify the revised walkthrough; production output only."""
from pathlib import Path
import hashlib
import json
import re
import subprocess
from PIL import Image, ImageDraw, ImageFont

R = Path(__file__).resolve().parent
OLD = R.parent / 'SERAPH-Cinematic-2026-11-18'
FF = 'C:/Program Files/ShareX/ffmpeg.exe'
m = json.loads((R / 'edit-manifest.json').read_text(encoding='utf-8'))
out = R / 'SERAPH-Refined.mp4'


def run(args, log):
    p = subprocess.run([FF, '-hide_banner', '-y', *args], capture_output=True, text=True)
    (R / log).write_text(p.stderr, encoding='utf-8')
    p.check_returncode()
    return p


preserved = {}
for name in m['unchanged_segments']:
    old_hash = hashlib.sha256((OLD / 'segments' / f'{name}.mp4').read_bytes()).hexdigest()
    new_hash = hashlib.sha256((R / 'segments' / f'{name}.mp4').read_bytes()).hexdigest()
    assert old_hash == new_hash, name
    preserved[name] = new_hash

run(['-i', str(R / 'SERAPH-Refined-Picture.mp4'), '-i', str(R / 'assets/final-mix.wav'),
     '-i', str(R / 'SERAPH-Refined.srt'), '-map', '0:v:0', '-map', '1:a:0', '-map', '2:0',
     '-map_metadata', '-1', '-map_chapters', '-1', '-c:v', 'copy', '-c:a', 'aac',
     '-b:a', '256k', '-ar', '48000', '-c:s', 'mov_text', '-metadata:s:s:0', 'language=eng',
     '-disposition:s:0', '0', '-t', str(m['duration_seconds']), '-movflags', '+faststart', str(out)],
    'export.log')
print('Export complete. Decoding all video frames and audio.', flush=True)
decode = run(['-v', 'warning', '-xerror', '-i', str(out), '-map', '0:v:0', '-map', '0:a:0',
              '-progress', 'pipe:1', '-nostats', '-f', 'null', '-'], 'qc/decode.log')
frame_count = int(re.findall(r'^frame=(\d+)', decode.stdout, re.M)[-1])
assert frame_count == round(m['duration_seconds'] * m['fps']), frame_count
measure = run(['-i', str(out), '-map', '0:a:0', '-af',
               'loudnorm=I=-16:TP=-1.5:LRA=8:print_format=json', '-f', 'null', '-'],
              'qc/audio-analysis.log')
loud = json.loads(re.search(r'\{\s*"input_i".*?\}', measure.stderr, re.S).group())
font = ImageFont.truetype('C:/Windows/Fonts/segoeui.ttf', 20)


def contact_sheet(items, filename, prefix):
    sheet = Image.new('RGB', (1600, ((len(items) + 3) // 4) * 280), '#050606')
    for i, (t, label) in enumerate(items):
        path = R / 'qc' / f'{prefix}-{i:02d}.jpg'
        run(['-ss', str(t), '-i', str(out), '-frames:v', '1', '-q:v', '2', str(path)],
            'qc/extract.log')
        x, y = (i % 4) * 400, (i // 4) * 280
        with Image.open(path) as image:
            sheet.paste(image.convert('RGB').resize((400, 225), Image.Resampling.LANCZOS), (x, y))
        ImageDraw.Draw(sheet).text((x + 12, y + 232), f'{t:.2f}s  {label}', font=font, fill='#e3c76a')
    sheet.save(R / 'qc' / filename, quality=96)


contact_sheet([((s['start'] + s['end']) / 2, s['name'].upper()) for s in m['scenes']],
              'Final-contact-sheet.jpg', 'scene')
cut_times = [6.77, 6.87, 7.1, 10.0, 10.12, 10.25, 30.8, 31.1,
             32.9, 33.1, 36.1, 36.3, 39.3, 39.5, 42.5, 42.7]
contact_sheet([(t, '') for t in cut_times], 'Transition-contact-sheet.jpg', 'transition')
contact_sheet([(8.6, 'GLOBE'), (31.9, 'THREE LENSES'), (34.5, 'HAWKES'),
               (37.7, 'RMT'), (40.9, 'HAMILTON')], 'Animation-contact-sheet.jpg', 'animation')
run(['-ss', '85.4', '-i', str(out), '-frames:v', '1', '-q:v', '1',
     str(R / 'SERAPH-Refined-Poster.jpg')], 'qc/poster.log')
placements = json.loads((R / 'voiceover/placement.json').read_text(encoding='utf-8'))
report = {
    'video': out.name, 'bytes': out.stat().st_size, 'duration_seconds': m['duration_seconds'],
    'resolution': m['resolution'], 'fps': m['fps'],
    'expected_video_frames': round(m['duration_seconds'] * m['fps']),
    'decoded_video_frames': frame_count, 'full_decode_passed': True,
    'decode_warnings': decode.stderr.strip(),
    'audio_integrated_lufs': float(loud['input_i']),
    'audio_true_peak_dbtp': float(loud['input_tp']),
    'audio_loudness_range_lu': float(loud['input_lra']),
    'all_voice_segments_fit': all(s['spoken_end'] <= s['end'] + .04 for s in placements),
    'voice': 'AI-generated en-US-GuyNeural',
    'captions': 'Optional embedded English captions and adjacent SRT',
    'original_walkthrough': str(OLD / 'SERAPH-Cinematic.mp4'),
    'unchanged_visual_segments_sha256': preserved,
    'modified_visual_segments': ['globe', 'pillars'],
    'animation_times_seconds': {'globe': [6.8667, 10.1167], 'three_lenses': [30.8667, 32.9667],
                               'hawkes': [32.9667, 36.1667], 'rmt': [36.1667, 39.3667],
                               'hamilton': [39.3667, 42.5667]},
    'ui_capture_date': '2026-11-18', 'application_code_modified': False,
    'synthetic_animation_status': 'Illustrative and labelled; real UI evidence retained',
    'music': 'Elegant Technology by penguinmusic / Pixabay',
    'music_source': 'https://pixabay.com/music/corporate-elegant-technology-139187/',
    'music_qa': 'Technical loudness, peak and narration placement checks; no listening-by-ear claim',
}
assert report['audio_true_peak_dbtp'] < 0, report
assert report['all_voice_segments_fit'], report
(R / 'qc/Verification.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps({k: report[k] for k in ['video', 'bytes', 'duration_seconds', 'decoded_video_frames',
    'full_decode_passed', 'decode_warnings', 'audio_integrated_lufs', 'audio_true_peak_dbtp',
    'all_voice_segments_fit']}, indent=2), flush=True)
