# SERAPH — remastered visual showcase

Open **SERAPH-Showcase-Remastered.mp4**. The new edit runs approximately 73 seconds at 1920 × 1080 / 30 fps, with H.264 video, AAC stereo audio and optional SRT captions. It is a music-led visual showcase with no voiceover.

All UI shots were freshly captured from the running redesigned application on 31 October 2026. Detail captures use 2× or 3× browser pixel density; still shots are cropped and downsampled, never enlarged beyond their source resolution. The globe uses 120 actual browser frames, retimed for the edit. Individual charts and parameters occupy larger portions of the screen than in the original showcase.

Page transitions use a short, ten-frame dip through black on musical beat boundaries. The SERAPH brand frame remains stable throughout, so navigation does not dissolve two pages of text together. Intro and outro graphics are editorial decoration, not model output.

The sequence covers the global command centre, historical replay, Hawkes parameters, RMT spectrum, spectral evolution, the market-mode contribution, Hamilton research covariates, early warning, and evaluation. It preserves the distinction between historical and current observations, source geography and geographic risk, rank-one contributions and a full correlation matrix, and research forecasts and validated predictive skill. Hamilton's unpopulated regime-history columns are identified; the displayed historical lines are its observed covariates.

Music: **“Close Up” by Michael Ramir C.**, from [Mixkit's technology collection](https://mixkit.co/free-stock-music/tag/technology/), under the [Mixkit Stock Music Free License](https://mixkit.co/license/#musicFree). The source MP3 is https://assets.mixkit.co/music/1167/1167.mp3. The soundtrack replaces the original procedural ambient score, with bass and drums, a short opening fade, a deliberate closing fade, and peak-limited loudness normalization. Saved license evidence is in `assets/`. This is a synchronized video edit, not a standalone music release.

The prior video and unfinished v2 folder remain preserved. Application source and research results were not edited for this production. Browser automation dependencies were installed into a temporary tooling directory outside the project environment.

Re-render from the repository root on this Windows installation:

```powershell
.\.venv\Scripts\python.exe 'outputs/SERAPH-Showcase-2026-10-31-v3/render_showcase.py'
```

The renderer uses the installed ShareX FFmpeg, Windows Segoe/Consolas fonts, Pillow, and the saved captures. No running application is needed to re-render. `capture_ui.py`, `capture_details.py` and `capture_motion.py` document capture steps; they need the local app at port 8521 and Playwright in `C:/Users/Arlop/AppData/Local/Temp/seraph-video-tools`.

`edit-manifest.json` records frame timing, placements and audio credit. `qc/` contains representative exported frames and technical verification. `capture-manifest.json` records the initial still captures; `source-hashes.json` covers all final media inputs.

Verified export: 73.13 seconds, 2,194 decoded frames, 1920 × 1080 at 30 fps. Full video/audio decode passed. Measured soundtrack loudness: −16.5 LUFS integrated, −1.7 dBFS true peak. Eleven exported scene frames and a page-transition sample were visually reviewed. The file is approximately 7 MB.
