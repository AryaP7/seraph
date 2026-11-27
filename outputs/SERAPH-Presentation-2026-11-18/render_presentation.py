"""Render the existing film with informational presenter copy."""
from pathlib import Path
import json
import subprocess
import sys
from PIL import Image, ImageDraw
import presentation_library as original
import insert_library as inserts

R = Path(__file__).resolve().parent
FF = 'C:/Program Files/ShareX/ffmpeg.exe'
m = json.loads((R / 'edit-manifest.json').read_text(encoding='utf-8'))


def frame(name, t, duration):
    return inserts.render(name, t, duration) if name in ('globe', 'pillars') else original.render(name, t, duration)


if '--preview' in sys.argv:
    sheet = Image.new('RGB', (1600, 1120), '#050606')
    for i, scene in enumerate(m['scenes']):
        duration = scene['end'] - scene['start']
        im = frame(scene['name'], duration * .55, duration)
        im.save(R / 'qc' / f"preview-{scene['name']}.jpg", quality=96)
        x, y = (i % 4) * 400, (i // 4) * 280
        sheet.paste(im.resize((400, 225), Image.Resampling.LANCZOS), (x, y))
        ImageDraw.Draw(sheet).text((x + 12, y + 232), scene['name'].upper(),
                                  font=original.font(20), fill='#e3c76a')
    sheet.save(R / 'qc/Presentation-storyboard.jpg', quality=96)
    print('Presentation storyboard ready.', flush=True)
    sys.exit()

for scene in m['scenes']:
    name = scene['name']
    if name in m['unchanged_segments']:
        continue
    dest = R / 'segments' / f'{name}.mp4'
    if '--resume' in sys.argv and dest.exists() and dest.stat().st_size > 1000:
        continue
    print('Rendering ' + name, flush=True)
    with (R / 'segments' / f'{name}.log').open('w') as log:
        p = subprocess.Popen([FF, '-hide_banner', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
            '-s', '1920x1080', '-r', '30', '-i', '-', '-an', '-c:v', 'libx264', '-preset', 'fast',
            '-crf', '17', '-pix_fmt', 'yuv420p', '-threads', '6', str(dest)],
            stdin=subprocess.PIPE, stdout=log, stderr=log)
        for i in range(scene['frames']):
            p.stdin.write(frame(name, i / 30, scene['end'] - scene['start']).tobytes())
        p.stdin.close()
        if p.wait():
            raise RuntimeError(name + ' render failed')

concat = R / 'assets/picture.ffconcat'
concat.write_text('ffconcat version 1.0\n' + '\n'.join(
    f"file '../segments/{s['name']}.mp4'" for s in m['scenes']) + '\n', encoding='utf-8')
with (R / 'picture-join.log').open('w') as log:
    subprocess.run([FF, '-y', '-f', 'concat', '-safe', '0', '-i', str(concat), '-c', 'copy',
                    '-movflags', '+faststart', str(R / 'SERAPH-Presentation-Picture.mp4')],
                   stdout=log, stderr=log, check=True)
print('Presentation picture complete.', flush=True)
