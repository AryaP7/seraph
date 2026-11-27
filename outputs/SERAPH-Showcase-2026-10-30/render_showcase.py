"""Render a 75-second showcase from genuine SERAPH UI captures.
This is an output-only media project; it does not modify application code.
"""
from pathlib import Path
import json, subprocess, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
FFMPEG = Path(r"C:\Program Files\ShareX\ffmpeg.exe")
FPS, WIDTH, HEIGHT = 30, 1920, 1080
BG, GOLD, TEXT, MUTED = "0x060607", "0xC9A63A", "0xE6E2D8", "0xA8A39A"
for d in ("assets", "segments", "qc"):
    (ROOT / d).mkdir(exist_ok=True)

# One raster wordmark keeps letter rendering identical across every transition.
brand = Image.new("RGBA", (190, 40), (0, 0, 0, 0))
brand_draw = ImageDraw.Draw(brand)
brand_font = ImageFont.truetype("C:/Windows/Fonts/seguisb.ttf", 26)
brand_top = brand_draw.textbbox((0, 0), "S E R A P H", font=brand_font)[1]
brand_draw.text((0, -brand_top), "S E R A P H", font=brand_font, fill="#C9A63A")
brand.save(ROOT / "assets" / "seraph-brand.png")

def text_filter(key, text, x, y, size, color=TEXT, font="segoeui.ttf", extra=""):
    p = ROOT / "assets" / (key + ".txt")
    p.write_text(text, encoding="utf-8")
    f = f"drawtext=fontfile='C\\:/Windows/Fonts/{font}':textfile='assets/{key}.txt':x={x}:y={y}:fontsize={size}:fontcolor={color}"
    return f + (":" + extra if extra else "")

def base_filters(n, badge):
    return [
        "drawgrid=width=96:height=96:thickness=1:color=0xC9A63A@0.025",
        "drawbox=x=80:y=100:w=1760:h=1:color=0xC9A63A@0.23:t=fill",
        "drawbox=x=80:y=1020:w=1760:h=1:color=0xC9A63A@0.23:t=fill",
        text_filter(f"{n}_badge", badge, "w-tw-80", 49, 20, MUTED, "consola.ttf"),
        text_filter(f"{n}_index", f"{n+1:02d} / 09", "w-tw-80", 1033, 18, MUTED, "consola.ttf"),
        text_filter(f"{n}_footer", "SYSTEMIC RISK  /  INTERFACE SHOWCASE", 80, 1033, 18, MUTED, "consola.ttf"),
    ]

scenes = [
    dict(kind="title", name="intro", d=5, badge="ACTUAL APPLICATION CAPTURES"),
    dict(kind="motion", name="globe", d=12, badge="ILLUSTRATIVE MAP LAYER", title="THE WORLD.\nIN CONTEXT.", sub="Explore geographic context,\nsectors and strategic assets.", note="Visual preview • not measured market risk.", sequence="globe"),
    dict(kind="motion", name="india", d=8, badge="ILLUSTRATIVE MAP LAYER", title="FOCUS ON\nINDIA.", sub="Move from the global view\nto the regional picture.", note="Preview values remain explicitly illustrative.", sequence="india"),
    dict(kind="still", name="history", d=11, badge="HISTORICAL REPLAY • 30 APR 2020", title="REPLAY THE MARKET.", sub="Read the composite alongside market history.", note="CSRS is a state score, not a probability of a future loss.", file="historical.png", crop=(1220,440,20,231), y=280),
    dict(kind="still", name="pillars", d=10, badge="HISTORICAL RESEARCH • PARTIAL COVERAGE", title="THREE DISTINCT LENSES.", sub="Contagion. Correlation. Regime dynamics.", note="Hawkes • RMT • Hamilton. Availability and exclusions stay visible.", file="pillars.png", crop=(1220,313,20,324), y=330),
    dict(kind="still", name="attribution", d=8, badge="SELECTED HISTORICAL DECISION", title="SEE WHAT DRIVES THE SCORE.", sub="Signed contributions and effective weights.", note="A missing or excluded pillar is never presented as a measured zero.", file="attribution.png", crop=(1220,286,20,334), y=350),
    dict(kind="still", name="warning", d=10, badge="RESEARCH FORECAST • UNVALIDATED", title="SEPARATE RISK FROM FORECAST.", sub="Probability, threshold and horizon — shown together.", note="A no-warning state is not a guarantee. Predictive skill is not established.", file="warning.png", crop=(1220,290,20,253), y=345),
    dict(kind="still", name="evidence", d=9, badge="RETROSPECTIVE RESEARCH RESULTS", title="KEEP THE EVIDENCE VISIBLE.", sub="Inspect outcomes, calibration and alarm history.", note="Retrospective replay describes the experiment; it does not prove foresight.", file="research-history.png", crop=(1220,410,20,305), y=290),
    dict(kind="outro", name="outro", d=6, badge="RESEARCH PROTOTYPE"),
]

def sequence_input(name):
    timing = json.loads((ROOT/"captures"/f"{name}-timing.json").read_text())
    diffs = np.diff([r["ms"] for r in timing])
    tail = float(np.median(diffs)) if len(diffs) else 60.0
    duration = (timing[-1]["ms"] + tail)/1000
    rows = ["ffconcat version 1.0"]
    for i,row in enumerate(timing):
        dt = ((timing[i+1]["ms"]-row["ms"]) if i+1<len(timing) else tail)/1000
        rows += [f"file '{row['file']}'", f"duration {dt:.6f}"]
    rows += [f"file '{timing[-1]['file']}'"]
    p = ROOT/"captures"/f"{name}.ffconcat"
    p.write_text("\n".join(rows)+"\n",encoding="utf-8")
    return ["-f","concat","-safe","0","-i",str(p)], duration

def run(cmd, log):
    with (ROOT/log).open("w",encoding="utf-8") as handle:
        p=subprocess.run([str(FFMPEG),"-hide_banner","-y",*cmd],cwd=ROOT,stdout=handle,stderr=subprocess.STDOUT)
    if p.returncode:
        raise RuntimeError(f"ffmpeg failed; inspect {log}")

for n,s in enumerate(scenes):
    out=ROOT/"segments"/f"{n:02d}-{s['name']}.mp4"
    args=["-f","lavfi","-i",f"color=c={BG}:s={WIDTH}x{HEIGHT}:r={FPS}:d={s['d']}"]
    filters=base_filters(n,s["badge"])
    if s["kind"] in ("title","outro"):
        if s["kind"]=="title":
            filters += [
                "drawbox=x=80:y=262:w=96:h=5:color=0xC9A63A:t=fill",
                text_filter(f"{n}_kicker","NSE  /  QUANTITATIVE RESEARCH",80,296,26,GOLD,"consola.ttf"),
                text_filter(f"{n}_hero","S E R A P H",70,368,142,TEXT,"segoeuil.ttf"),
                text_filter(f"{n}_sub","Market risk. Seen in context.",84,558,56,TEXT,"segoeuil.ttf"),
                text_filter(f"{n}_support","A visual tour of the working research interface",86,662,29,MUTED),
                text_filter(f"{n}_scope","Research outputs and illustrative map layers are identified throughout.",86,902,24,MUTED),
            ]
        else:
            filters += [
                text_filter(f"{n}_hero","S E R A P H",80,315,116,TEXT,"segoeuil.ttf"),
                "drawbox=x=86:y=497:w=110:h=4:color=0xC9A63A:t=fill",
                text_filter(f"{n}_line","MEASURE. EXPLAIN. EXPLORE.",84,540,61,GOLD,"seguisb.ttf"),
                text_filter(f"{n}_sub","Three pillars. One research interface.",86,658,37,TEXT,"segoeuil.ttf"),
                text_filter(f"{n}_scope","Research prototype • predictive skill is not established.",86,901,27,MUTED),
            ]
        graph="[0:v]"+",".join(filters)+",format=yuv420p[v]"
    elif s["kind"]=="motion":
        extra, raw_duration=sequence_input(s["sequence"])
        args += extra
        filters += [text_filter(f"{n}_title_{line}", text, 80, 290 + line * 124,
                                91, TEXT, "seguisb.ttf")
                    for line, text in enumerate(s["title"].splitlines())]
        filters += [
            "drawbox=x=84:y=546:w=94:h=4:color=0xC9A63A:t=fill",
            text_filter(f"{n}_note",s["note"],84,865,25,GOLD),
        ]
        filters += [text_filter(f"{n}_sub_{line}", text, 84, 590 + line * 48,
                                34, TEXT, "segoeuil.ttf")
                    for line, text in enumerate(s["sub"].splitlines())]
        graph=(f"[1:v]setpts={s['d']/raw_duration:.8f}*PTS,fps={FPS},"
               "crop=642:710:315:0,scale=884:978:flags=lanczos,setsar=1[shot];"
               "[0:v][shot]overlay=x=976:y=20:shortest=1[comp];"
               "[comp]"+",".join(filters)+",format=yuv420p[v]")
    else:
        args += ["-loop","1","-framerate",str(FPS),"-i",str(ROOT/"captures"/s["file"])]
        cw,ch,cx,cy=s["crop"]
        filters += [
            text_filter(f"{n}_title",s["title"],80,145,65,TEXT,"seguisb.ttf"),
            text_filter(f"{n}_sub",s["sub"],84,229,32,MUTED,"segoeuil.ttf"),
            text_filter(f"{n}_note",s["note"],84,959,25,GOLD),
        ]
        graph=(f"[1:v]crop={cw}:{ch}:{cx}:{cy},scale=1760:-2:flags=lanczos,setsar=1[shot];"
               f"[0:v][shot]overlay=x=80:y='{s['y']}+6*(1-t/{s['d']})':shortest=1[comp];"
               "[comp]"+",".join(filters)+",format=yuv420p[v]")
    run([*args,"-filter_complex_threads","2","-filter_complex",graph,"-map","[v]",
         "-t",str(s["d"]),"-an","-c:v","libx264","-preset","fast","-crf","18",
         "-threads","4","-r",str(FPS),"-video_track_timescale","15360",str(out)],f"segments/{n:02d}-render.log")
    print(f"Rendered {n+1}/9: {s['name']}",flush=True)

# Original, locally synthesized ambient score. No sampled/licensed music.
seconds=sum(s["d"] for s in scenes)-0.5*(len(scenes)-1)
rate=48000
t=np.arange(int(seconds*rate),dtype=np.float32)/rate
left=np.zeros_like(t);right=np.zeros_like(t)
progression=((50,57,60,65),(46,53,57,62),(48,55,60,64),(45,52,57,60))
for j,start in enumerate(np.arange(0,seconds,8)):
    mask=(t>=start)&(t<min(start+10,seconds))
    tt=t[mask]-start
    env=np.minimum(tt/1.8,1)*np.minimum((10-tt)/2.4,1)
    env=np.clip(env,0,1)
    for k,midi in enumerate(progression[j%4]):
        hz=440*2**((midi-69)/12)
        l=(np.sin(2*np.pi*hz*tt)+0.16*np.sin(2*np.pi*2*hz*tt))*env*.021
        r=(np.sin(2*np.pi*(hz*1.0014)*tt)+0.16*np.sin(2*np.pi*2*hz*tt))*env*.021
        left[mask]+=l; right[mask]+=r
for j,start in enumerate(np.arange(1,seconds,1.0)):
    i=int(start*rate); nn=min(int(1.8*rate),len(t)-i)
    tt=np.arange(nn,dtype=np.float32)/rate
    midi=(74,77,81,79,72,77,76,69)[j%8]
    hz=440*2**((midi-69)/12)
    bell=(np.sin(2*np.pi*hz*tt)+.18*np.sin(2*np.pi*hz*2.01*tt))
    bell*=np.minimum(tt/.025,1)*np.exp(-tt*3.7)*.022
    pan=.3 if j%2 else .7
    left[i:i+nn]+=bell*(1-pan); right[i:i+nn]+=bell*pan
fade=np.minimum(t/3,1)*np.minimum((seconds-t)/4,1)
music=np.column_stack((left*fade,right*fade))
music=np.clip(music,-1,1)
with wave.open(str(ROOT/"assets"/"original-ambient.wav"),"wb") as f:
    f.setnchannels(2);f.setsampwidth(2);f.setframerate(rate)
    f.writeframes((music*32767).astype("<i2").tobytes())

args=[]
for n,s in enumerate(scenes):
    args += ["-i",str(ROOT/"segments"/f"{n:02d}-{s['name']}.mp4")]
args += ["-i",str(ROOT/"assets"/"original-ambient.wav")]
graph=[]
previous="0:v";offset=scenes[0]["d"]-.5
for n in range(1,len(scenes)):
    tag=f"x{n}"
    graph.append(f"[{previous}][{n}:v]xfade=transition=fade:duration=0.5:offset={offset:.3f}[{tag}]")
    previous=tag
    offset+=scenes[n]["d"]-.5
graph.append("movie=assets/seraph-brand.png,format=rgba[brand]")
graph.append(f"[{previous}][brand]overlay=80:46:repeatlast=1,fade=t=in:d=0.6,fade=t=out:st={seconds-1}:d=1,format=yuv420p[v]")
run([*args,"-filter_complex_threads","2","-filter_complex",";".join(graph),
     "-map","[v]","-map","9:a:0","-t",str(seconds),"-c:v","libx264","-preset","fast",
     "-crf","18","-threads","4","-c:a","aac","-b:a","160k","-movflags","+faststart",
     "-metadata","title=SERAPH — Visual Showcase",
     "-metadata","comment=Actual UI captures; illustrative map layers and retrospective research are labelled.",
     str(ROOT/"SERAPH-Showcase.mp4")],"final-render.log")

def stamp(v):
    ms=round(v*1000);h,ms=divmod(ms,3600000);m,ms=divmod(ms,60000);ss,ms=divmod(ms,1000)
    return f"{h:02d}:{m:02d}:{ss:02d},{ms:03d}"
captions=[
    "SERAPH. Market risk, seen in context.",
    "Explore the global view. Map values here are illustrative.",
    "Focus on India, sectors and strategic assets.",
    "Replay historical market risk alongside benchmark returns.",
    "Hawkes, RMT and Hamilton. Three distinct analytical perspectives.",
    "Inspect signed contributions, effective weights and exclusions.",
    "Read the research forecast separately from the risk-state score.",
    "Keep retrospective outcomes, calibration and limitations visible.",
    "SERAPH. Measure. Explain. Explore. A research prototype.",
]
start=0;blocks=[];manifest=[]
for n,(s,c) in enumerate(zip(scenes,captions)):
    end=start+s["d"]
    blocks.append(f"{n+1}\n{stamp(start)} --> {stamp(min(end-.5,seconds) if n<len(scenes)-1 else seconds)}\n{c}\n")
    manifest.append({**s,"start":start,"end":min(end,seconds)})
    start=end-.5
(ROOT/"SERAPH-Showcase.srt").write_text("\n".join(blocks),encoding="utf-8")
(ROOT/"edit-manifest.json").write_text(json.dumps({"duration_seconds":seconds,"resolution":[WIDTH,HEIGHT],
    "fps":FPS,"sources":"Actual browser captures of SERAPH. No application code edits.",
    "audio":"Original procedural ambient score; no narration.",
    "scenes":manifest},ensure_ascii=False,indent=2),encoding="utf-8")
for n,sec in enumerate([2.5,10,20,29,39,47,56,65,72]):
    run(["-ss",str(sec),"-i",str(ROOT/"SERAPH-Showcase.mp4"),"-frames:v","1",
         str(ROOT/"qc"/f"{n:02d}.png")],f"qc/{n:02d}.log")
print(f"COMPLETE: {seconds:.1f}s, {WIDTH}x{HEIGHT}, {FPS}fps",flush=True)

