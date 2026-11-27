# SERAPH — revised visual showcase

**Play with narration:** `SERAPH-Showcase-v2-Narrated.mp4` — 73.10 seconds, 1920×1080, 30 fps, H.264/AAC.

The narrated version adds a natural AI-generated English voice, timed to all nine sections. Music automatically lowers during speech. `SERAPH-Showcase-v2-Narrated.srt` provides matching captions, and `SERAPH-Voiceover-Script.txt` contains the spoken script.

The earlier music-only version remains available as `SERAPH-Showcase-v2.mp4`.

The new edit uses refreshed research and warning screens captured on 17 November 2026, alongside the updated globe footage captured on 31 October. The original black and amber palette is preserved. Application code was not modified by this media task, and the original video remains in `../SERAPH-Showcase-2026-10-30/`.

## What changed

- Replaced the procedural ambient soundtrack with a produced electronic track.
- Timed clean cuts to the music, with no crossfading between dense text pages.
- Added large, readable explanations and close-ups of the actual UI charts.
- Rendered exported chart vectors at high resolution, preserving their original geometry and colour transparency.
- Included brief full-interface shots for context before the larger details.
- Kept historical, partial-coverage, stale and unvalidated labels explicit.

## Files

- `SERAPH-Showcase-v2-Narrated.mp4` — finished video with voice-over and music.
- `SERAPH-Showcase-v2-Narrated.srt` — captions matching the spoken narration.
- `SERAPH-Voiceover-Script.txt` — complete timed voice-over script.
- `SERAPH-Showcase-v2.mp4` — finished video.
- `SERAPH-Showcase-v2.srt` — optional captions.
- `SERAPH-Showcase-v2-preview.jpg` — nine-frame contact sheet.
- `captures/` — source browser captures, including refreshed screens.
- `edit-manifest.json` — scene timing, source dates and music provenance.
- `qc/verification.json` — export verification results.

## Quality checks

The narrated export passed a full decode check. All nine voice segments fit inside their matching scenes. Its video stream is byte-identical to the music-only export, preserving visual quality. The final narration/music mix measures −16.01 LUFS integrated and −2.10 dBTP true peak, with no clipping. Results are recorded in `voiceover/verification.json`.

The full export decoded successfully without FFmpeg errors. Representative frames from all nine scenes and frames immediately around three page cuts were inspected. The soundtrack measures approximately −16.6 LUFS integrated with a −1.47 dBTP true peak after AAC encoding. The video is 73.10 seconds and contains 2,193 frames.

Source browser captures are 1280×720. Chart close-ups are rendered from the actual exported SVGs to retain sharper labels and geometry in the 1080p video. The large titles and explanations are editorial additions, not changes to the application interface. Some fine print in the brief full-page context shots remains small; the close-ups carry the main information.

## Music credit and permitted use

“Close Up” by **Michael Ramir C.**, obtained from [Mixkit's technology music collection](https://mixkit.co/free-stock-music/tag/technology/), under the [Mixkit Stock Music Free License](https://mixkit.co/license/#musicFree).

The licence allows educational videos and commercial/non-commercial web or social-media video use. Do not redistribute the source music as a standalone track or claim ownership of it. The saved source and licence evidence are in `assets/`.

## Voice-over provenance

Narration is AI-generated using Microsoft Guy Online (Natural), `en-US-GuyNeural`, through [edge-tts](https://github.com/rany2/edge-tts). No real person's voice was cloned. Voice settings, individual takes, placement timing and the mix are kept under `voiceover/`. The speech tool was installed only inside this media output folder; application dependencies and source code were not modified.

## Research context

The globe shows source geography rather than measured geographic risk. The historical CSRS example is a contemporaneous state score with partial model coverage, not a future-loss probability. The matrix visual is the leading rank-one market-mode contribution, not the full correlation matrix. The warning output is saved, stale at capture, and unvalidated. The showcase makes no claim of measured predictive success.
