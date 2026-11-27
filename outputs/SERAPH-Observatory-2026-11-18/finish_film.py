"""Package and inspect the cinematic media export, without touching application code."""
from pathlib import Path
import json,subprocess,re
from PIL import Image,ImageDraw,ImageFont

R=Path(__file__).resolve().parent
FF='C:/Program Files/ShareX/ffmpeg.exe'
m=json.loads((R/'edit-manifest.json').read_text())
out=R/'SERAPH-Observatory.mp4'
def run(args,log):
    p=subprocess.run([FF,'-hide_banner','-y',*args],capture_output=True,text=True)
    (R/log).write_text(p.stderr,encoding='utf-8')
    p.check_returncode()
    return p

meta=[';FFMETADATA1','title=SERAPH | See the structure. Keep the evidence.',
      'comment=Fresh SERAPH UI captures from 18 November 2026. AI-generated English narration. Historical and unvalidated research status retained.',
      'artist=SERAPH','copyright=Music: Close Up by Michael Ramir C / Mixkit Stock Music Free License']
for s in m['scenes']:
    meta.extend(['[CHAPTER]','TIMEBASE=1/1000',f"START={round(s['start']*1000)}",f"END={round(s['end']*1000)}",'title='+s['name'].replace('_',' ').title()])
(R/'assets/chapters.ffmeta').write_text('\n'.join(meta)+'\n',encoding='utf-8')
run(['-i',str(R/'SERAPH-Observatory-Picture.mp4'),'-i',str(R/'assets/final-mix.wav'),
     '-i',str(R/'SERAPH-Observatory.srt'),
     '-map','0:v:0','-map','1:a:0','-map','2:0','-map_metadata','-1','-map_chapters','-1',
     '-c:v','copy','-c:a','aac','-b:a','256k','-ar','48000','-c:s','mov_text',
     '-metadata:s:s:0','language=eng',
     '-disposition:s:0','0','-t',str(m['duration_seconds']),'-movflags','+faststart',str(out)],'export.log')
print('Final video exported. Checking every frame.',flush=True)
decode=run(['-v','warning','-xerror','-i',str(out),'-map','0:v:0','-map','0:a:0','-progress','pipe:1','-nostats','-f','null','-'],'qc/decode.log')
frame_count=int(re.findall(r'^frame=(\d+)',decode.stdout,re.M)[-1])
assert frame_count==round(m['duration_seconds']*m['fps']),frame_count
measure=run(['-i',str(out),'-map','0:a:0','-af','loudnorm=I=-16:TP=-1.5:LRA=8:print_format=json','-f','null','-'],'qc/audio-analysis.log')
loud=json.loads(re.search(r'\{\s*"input_i".*?\}',measure.stderr,re.S).group())
sheet=Image.new('RGB',(1600,1120),'#050606')
font=ImageFont.truetype('C:/Windows/Fonts/segoeui.ttf',20)
for i,s in enumerate(m['scenes']):
    t=(s['start']+s['end'])/2
    path=R/'qc'/f"export-{s['name']}.jpg"
    run(['-ss',str(t),'-i',str(out),'-frames:v','1','-q:v','2',str(path)],'qc/extract.log')
    image=Image.open(path).convert('RGB');x=(i%4)*400;y=(i//4)*280
    sheet.paste(image.resize((400,225),Image.Resampling.LANCZOS),(x,y))
    ImageDraw.Draw(sheet).text((x+12,y+232),f"{t:.1f}s  {s['name'].upper()}",font=font,fill='#e3c76a')
sheet.save(R/'qc/Final-contact-sheet.jpg',quality=96)
run(['-ss','67.7','-i',str(out),'-frames:v','1','-q:v','1',str(R/'SERAPH-Observatory-Poster.jpg')],'qc/poster.log')
# Inspect both sides of selected chapter cuts, including the detail match cut.
cut_times=[4.46,4.58,4.75,15.9,16.0,16.17,29.7,29.875,61.6,61.8,62.4,63.5,64.0,64.3,70.9]
cut_sheet=Image.new('RGB',(1600,1120),'#050606')
for i,t in enumerate(cut_times):
    p=R/'qc'/f'transition-{t:.2f}.jpg'
    run(['-ss',str(t),'-i',str(out),'-frames:v','1','-q:v','2',str(p)],'qc/extract.log')
    x=(i%4)*400;y=(i//4)*280
    cut_sheet.paste(Image.open(p).resize((400,225),Image.Resampling.LANCZOS),(x,y))
    ImageDraw.Draw(cut_sheet).text((x+12,y+232),f'{t:.2f}s',font=font,fill='#e3c76a')
cut_sheet.save(R/'qc/Transition-contact-sheet.jpg',quality=95)
placements=json.loads((R/'voiceover/placement.json').read_text())
report={'video':out.name,'bytes':out.stat().st_size,'duration_seconds':m['duration_seconds'],
        'resolution':m['resolution'],'fps':m['fps'],'expected_video_frames':round(m['duration_seconds']*m['fps']),
        'decoded_video_frames':frame_count,'full_decode_passed':True,'decode_warnings':decode.stderr.strip(),
        'audio_integrated_lufs':float(loud['input_i']),'audio_true_peak_dbtp':float(loud['input_tp']),
        'audio_loudness_range_lu':float(loud['input_lra']),
        'all_voice_segments_fit':all(s['spoken_end']<=s['end']+0.04 for s in placements),
        'voice':'AI-generated en-US-GuyNeural','captions':'Optional embedded English captions and adjacent SRT',
        'fresh_ui_capture_date':'2026-11-18','application_code_modified':False,
        'concept_art':'Built-in image generation, prompt retained in assets/Art-direction.txt',
        'concept_animation':'Original orbital network, iris, particle tunnel and illustrative pillar sequences',
        'actual_software_inserts':['software','evidence']}
assert report['audio_true_peak_dbtp']<0,report
assert report['all_voice_segments_fit'],report
(R/'qc/Verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report,indent=2),flush=True)
