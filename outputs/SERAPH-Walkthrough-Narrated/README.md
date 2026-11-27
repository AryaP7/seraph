# SERAPH narrated walkthrough

Open **SERAPH-Narrated.mp4** for the finished 86-second video. The existing 1080p picture edit has been retimed to give each explanation space; the updated UI captures and clean page transitions are retained.

The generated British English narration explains each screen. The original electronic score is approximately 12 dB quieter before additional speech ducking, so the narration leads the mix. The video includes optional English captions; a matching `.srt` file is also supplied.

**SERAPH-Editing-Kit.zip** contains synchronized editing assets. Put the silent video, voice WAV and background music WAV at 00:00:00 on separate tracks. The script, captions and scene timing CSV are included. The WAVs are 48 kHz / 24-bit stereo. The music stem already has the volume reduction and speech ducking applied.

The narration uses the generic Microsoft `en-GB-RyanNeural` synthetic voice, generated using [edge-tts](https://github.com/rany2/edge-tts), with +8% synthesis rate and a further 1.06× pitch-preserving timing adjustment. No person's voice was cloned. Technical and research limitations visible in the UI are retained in the explanation.

Music: “Close Up” by Michael Ramir C., under the [Mixkit Stock Music Free License](https://mixkit.co/license/#musicFree). License evidence is included with the editing assets. The music stem is for editing this synchronized video, not standalone music distribution.

The earlier music-only export remains unchanged. No application source code or research data was modified.

To re-render from saved voice clips and the earlier showcase:

```powershell
.\.venv\Scripts\python.exe outputs/SERAPH-Walkthrough-Narrated/render_narrated.py
```

To regenerate speech after editing `narration/script.json`, move the affected cached MP3 files out of `narration/clips/`, then run `narration/generate_voice.py`. It requires network access and the isolated TTS tooling at `C:/Users/Arlop/AppData/Local/Temp/seraph-narration-tools`. Re-run the renderer afterward to update all timings and tracks. The renderer checks that the final duration remains within 60–90 seconds.

Technical verification is saved in `qc/verification.json`. The editing-kit README explains how to change the mix in any editor supporting separate video and audio tracks.
