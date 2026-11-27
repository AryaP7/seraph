# SERAPH visual showcase

`SERAPH-Showcase.mp4` is a 75-second edited showcase, 1920 x 1080 at 30 fps, with H.264 video and AAC stereo audio. `SERAPH-Showcase.srt` provides optional captions. There is no voiceover; the ambient soundtrack was synthesized locally for this video without samples or external music.

The visuals use actual browser captures of the existing application: the rotating globe, India view, historical risk score, three pillars, attribution, warning forecast, and retrospective evaluation. Title cards and transitions provide context. This is an edited visual tour, not a continuous recording or a claim that every feature has passed an audit.

The map layer is explicitly illustrative. Historical observations, incomplete pillar coverage, and unvalidated research forecasts retain their respective labels. A state score is not a future-loss probability, and retrospective results do not establish predictive skill.

Application source code was not changed to make this video. Media assets, captures, edit metadata, and the rendering script are contained in this output folder.

To reproduce the edit from the repository root on this machine:

```powershell
.\.venv\Scripts\python.exe 'outputs/SERAPH-Showcase-2026-10-30/render_showcase.py'
```

The renderer uses the installed FFmpeg at `C:/Program Files/ShareX/ffmpeg.exe`, Windows Segoe UI fonts, and Python NumPy and Pillow. `edit-manifest.json` records the scene structure; `qc/` contains representative frames for visual review.
