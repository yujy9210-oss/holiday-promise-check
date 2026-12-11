# Video quality check

File: `docs/video/holiday-promise-check.mp4`, recorded 2026-12-11 on the instance built by the third final run of commit `ea92ead` (`50e4016` before the history rewrite, see `docs/SHA_MAP.md`).

| Check | Tool | Result |
|---|---|---|
| Length | ffprobe | 162.08 s video, 162.04 s audio (limit 240 s) |
| Video stream | ffprobe | H.264, 1440x900, 25 fps, 4,052 frames |
| Audio stream | ffprobe | AAC, mono, 44.1 kHz |
| Size | ffprobe | 22.8 MB, 1.13 Mbit/s |
| Loudness | ffmpeg volumedetect | mean -16.3 dB, peak -2.2 dB (no clipping) |
| Silences of 0.5 s or more | ffmpeg silencedetect, -40 dB | 9: seven pauses of 1.3 to 1.4 s between segments, 7.4 s at 1:44 (intended hold on the "Sustained high humidity" card), 3.4 s at 2:30 (intended hold on the profile output) |
| Black frames | ffmpeg blackdetect | none |
| Picture frozen for 12 s or more | ffmpeg freezedetect | none |
| Frames | one every 9 s, `contact_sheet.jpg` | every frame shows the dashboard or terminal output with a subtitle; no password, token, user name or host path is visible |
| Subtitles | `holiday-promise-check.srt` | 31 cues, last one ends at 2:40.8 |

Known weaknesses, found on the contact sheet:

- At 1:39 the card already shows "Sustained high humidity" while the subtitle reads "Remove the change, and the issue is closed"; the picture is about two seconds behind the sentence in that segment.
- The voice is synthetic (flite). **Nobody has listened to the audio**: the checks above are measurements of the track, not a judgement of how intelligible or pleasant it is. Listen once before uploading.
- Terminal shots are real command output rendered in a page, not a terminal window (see `docs/VIDEO_SCRIPT.md`).

`waveform.png` is the waveform of the whole audio track.
