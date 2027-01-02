---
name: skilltta-task-guidance
---

# Shorten a classroom recording (remove idle openings + >2s pauses) using ffmpeg + Python

This workflow finds candidate “non-instruction” intervals, validates them conservatively (protect speech + protect silent visual instruction), renders a cut version, and emits a JSON report whose timestamps exactly match the delivered media.

**Key principle:** Do **not** drive cuts from a single fixed “silence dB threshold” alone. Classroom audio often has:
- **Quiet student replies** (must keep; simple energy heuristics often miss these).
- **Background noise** (can prevent `silencedetect` from firing even during true pauses).

Instead:
1) Use **VAD (voice activity detection)** to protect any speech.
2) Confirm “no-speech” intervals with a **visual activity check** to avoid removing silent instruction (writing/pointing/slide reveal/board movement).
3) Be conservative: when uncertain, **keep**.

## 0) Constraints checklist (what must *not* change)
- Keep **original order and speed**.
- No transitions, no inserted frames, no soundtrack replacement. Only **remove** time ranges.
- Remove:
  - Non-instructional opening *if present*.
  - Uninterrupted pauses **longer than 2 seconds** with **no teaching activity**.
- During questions: remove *waiting*, but **keep every audible reply** (including quiet students).
- “Still counts as instruction; do not cut” examples: writing, revealing new slide content, pointing at formulas, moving board to reveal material, demonstrating a procedure.
- Walking, camera cuts, a static slide, and an already completed formula do **not** by themselves count as new instruction.

## 1) Preflight validation (reusable patterns)
- Validate file paths exist and are readable; fail fast with `FileNotFoundError` / `ValueError`.
- Run external tools with `subprocess.run(..., check=True, capture_output=True, text=True, timeout=...)`.
- Treat ffmpeg stderr as data (detection logs).

## 2) Get authoritative duration (seconds from input start)
Always base all timestamps on the input’s timeline.

```bash
ffprobe -v error -show_entries format=duration -of default=nk=1:nw=1 data/input_video.mp4
```

Parse to float → `original_duration_seconds`.

## 3) Generate candidate cut intervals (speech-protected first, then confirm with picture)

**Tip (recommended):** if your workspace provides helper detectors (e.g., a pause detector and/or opening trimmer) that support **VAD**, **padding**, **merging**, and an optional **visual gate**, use them to generate a first-pass cut list. Even then, you must ensure the final `segments_removed` list exactly matches the rendered output timeline.

### 3.1 Extract analysis audio (do **not** use this as output audio)
WebRTC VAD expects 16-bit mono PCM at supported sample rates (e.g., 16000 Hz).

```bash
ffmpeg -y -hide_banner -i data/input_video.mp4 \
  -vn -ac 1 -ar 16000 -c:a pcm_s16le analysis.wav
```

Optional (analysis only) denoise to reduce constant HVAC noise confusing the VAD:

```bash
ffmpeg -y -hide_banner -i data/input_video.mp4 \
  -vn -ac 1 -ar 16000 -af 'highpass=f=120,afftdn' -c:a pcm_s16le analysis_denoised.wav
```

**Caution:** any audio preprocessing can also attenuate **very quiet speech**. If you use denoised audio for VAD, spot-check that quiet student replies are still detected, or run VAD on both original and denoised audio and take the **union** of speech regions.

### 3.2 Use VAD (preferred) to protect speech
Prefer `webrtcvad` (offline, lightweight). If unavailable, skip to §3.5.

Conservative settings matter:
- `aggressiveness=0` or `1` is safer for **quiet speech** (detects more speech → fewer risky cuts).
- Add **speech padding** (e.g., 0.15–0.25s) so cuts do not clip consonants.
- Add a small **speech hangover merge** (e.g., merge speech segments separated by ≤0.10–0.20s) to avoid boundary jitter turning one pause into multiple cuts.

Python sketch (frame-level VAD → speech segments → ‘no-speech’ gaps):

```python
import wave
import webrtcvad


def read_wav_mono_16bit(path):
    with wave.open(path, 'rb') as w:
        if w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise ValueError('VAD wav must be mono 16-bit')
        sr = w.getframerate()
        pcm = w.readframes(w.getnframes())
        dur = w.getnframes() / float(sr)
    return pcm, sr, dur


def vad_speech_segments(pcm, sr, *, frame_ms=30, aggressiveness=0):
    # WebRTC VAD supports 10/20/30 ms frames and 8/16/32/48 kHz.
    if frame_ms not in (10, 20, 30):
        raise ValueError('frame_ms must be 10/20/30')
    vad = webrtcvad.Vad(int(aggressiveness))

    bytes_per_frame = int(sr * frame_ms / 1000) * 2  # 16-bit mono
    n = len(pcm) // bytes_per_frame
    frame_s = frame_ms / 1000.0

    speech = []
    for i in range(n):
        frame = pcm[i * bytes_per_frame:(i + 1) * bytes_per_frame]
        speech.append(vad.is_speech(frame, sr))

    # Convert boolean mask → segments
    segs = []
    in_seg = False
    start = 0.0
    for i, is_sp in enumerate(speech + [False]):
        t = i * frame_s
        if is_sp and not in_seg:
            start = t
            in_seg = True
        elif (not is_sp) and in_seg:
            segs.append([start, t])
            in_seg = False
    return segs


def merge_intervals(ints, gap=0.0):
    ints = sorted(ints)
    out = []
    for s, e in ints:
        if not out or s > out[-1][1] + gap:
            out.append([s, e])
        else:
            out[-1][1] = max(out[-1][1], e)
    return out


def dilate_intervals(ints, pad, lo, hi):
    out = []
    for s, e in ints:
        out.append([max(lo, s - pad), min(hi, e + pad)])
    return merge_intervals(out, gap=0.0)


def invert_intervals(ints, lo, hi):
    cur = lo
    out = []
    for s, e in ints:
        if s > cur:
            out.append([cur, s])
        cur = max(cur, e)
    if cur < hi:
        out.append([cur, hi])
    return out


pcm, sr, wav_dur = read_wav_mono_16bit('analysis.wav')
speech_segs = vad_speech_segments(pcm, sr, frame_ms=30, aggressiveness=0)

# Merge across very short gaps so speech isn't fragmented by jitter/noise.
speech_segs = merge_intervals(speech_segs, gap=0.15)

# Protect boundaries: keep a little context around any detected speech.
speech_segs = dilate_intervals(speech_segs, pad=0.20, lo=0.0, hi=wav_dur)

no_speech = invert_intervals(speech_segs, lo=0.0, hi=wav_dur)

# Candidate removals: strictly > 2.0s ('longer than 2 seconds')
candidates = [[s, e] for s, e in no_speech if (e - s) > 2.0]
```

**Opening removal:** This naturally proposes an opening cut if there is no early speech. Only accept it after visual validation (§3.3) to avoid trimming through silent writing/slide setup.

### 3.3 Visual activity gate (recommended for silent instruction)
VAD alone cannot detect **silent teaching** (writing/pointing/slide reveal). A simple, conservative visual check can prevent many false-positive removals:

- Downsample to a few fps and low resolution.
- Compute frame-to-frame difference statistics.
- Also compare the **first vs last** frame to catch slow/persistent changes (e.g., writing that accumulates).
- If there is notable motion **or** persistent content change, assume instruction could be happening → **do not cut** (or at minimum, review manually).

Python sketch (no heavy dependencies beyond `numpy`):

```python
import numpy as np
import subprocess


def visual_change_stats(path, start, end, *, fps=3, w=160, h=90, margin=0.15):
    # Add a small margin so motion right at the boundary is still observed.
    s = max(0.0, start - margin)
    e = end + margin

    cmd = [
        'ffmpeg', '-hide_banner', '-loglevel', 'error',
        '-ss', f'{s:.3f}', '-to', f'{e:.3f}',
        '-i', path,
        '-vf', f'fps={fps},scale={w}:{h},format=gray',
        '-an', '-f', 'rawvideo', '-pix_fmt', 'gray', '-',
    ]
    p = subprocess.run(cmd, capture_output=True, check=True)
    raw = p.stdout

    frame_size = w * h
    n = len(raw) // frame_size
    if n < 2:
        return {'n': int(n), 'step_median': 0.0, 'step_p95': 0.0, 'end_to_end': 0.0}

    frames = np.frombuffer(raw[:n * frame_size], dtype=np.uint8).reshape(n, h, w)

    step = np.mean(np.abs(frames[1:].astype(np.int16) - frames[:-1].astype(np.int16)), axis=(1, 2))
    end_to_end = float(np.mean(np.abs(frames[-1].astype(np.int16) - frames[0].astype(np.int16))))

    return {
        'n': int(n),
        'step_median': float(np.median(step)),              # sustained motion (pointing/writing)
        'step_p95': float(np.percentile(step, 95)),         # spikes (slide reveal / board move / cut)
        'end_to_end': float(end_to_end),                    # persistent content change
    }


def visually_idle(st, *, step_median_thr=0.6, step_spike_thr=6.0, end_to_end_thr=0.8):
    # Conservative default:
    # - Require both low motion AND low persistent change to treat as safe-to-cut.
    return (
        st['step_median'] < step_median_thr
        and st['step_p95'] < step_spike_thr
        and st['end_to_end'] < end_to_end_thr
    )


kept_candidates = []
for s, e in candidates:
    st = visual_change_stats('data/input_video.mp4', s, e)
    if visually_idle(st):
        kept_candidates.append([s, e])
```

Tuning notes:
- Lower thresholds → fewer cuts (safer, fewer false positives; may miss some true pauses).
- Higher thresholds → more cuts (riskier; may remove writing/pointing/slide reveals).
- If you observe **silent pointing** being cut, decrease `step_median_thr` / `step_spike_thr` (stricter gate).
- If you observe long **silent walking** being kept and you want to remove it, explicitly verify that no instructional gesture/content change occurs; simple motion metrics cannot reliably distinguish ‘walking’ from ‘demonstrating’.

### 3.4 Merge/hysteresis to avoid micro-cuts
To satisfy ‘report each contiguous cut once’ and reduce boundary jitter:

- Merge overlaps and ‘touching’ removals.
- Also merge candidates separated by tiny gaps caused by frame rounding (e.g., `gap <= 0.03s`).
- Avoid producing multiple removals within a single long pause because of detector jitter; if two removals are separated by a very short kept island, re-check that island carefully (audio + video). If it’s truly non-instructional noise, merge into one removal.

### 3.5 `silencedetect` (fallback/diagnostic only; don’t cut from it blindly)
If VAD is not available, `silencedetect` can produce *candidates*, but always bias toward not cutting speech.

```bash
ffmpeg -hide_banner -i data/input_video.mp4 \
  -af 'silencedetect=noise=-35dB:d=2.01' \
  -f null - 2> silence.log
```

Guidelines if forced to use it:
- Treat output as a **hint list**.
- Consider multiple thresholds and pick the one that does **not** erase quiet replies.
- After parsing, still enforce `duration > 2.0` (not `>= 2.0`) and verify visually (§3.6).

### 3.6 Quick verification loop (highly recommended)
For each proposed cut, inspect about ±1s around boundaries (clamp start to ≥0):

```bash
# Play from (start-1) to (end+1)
ffplay -autoexit -ss <max(0,start-1)> -t <(end-start)+2> data/input_video.mp4
```

Keep the interval **only if**:
- No speech (including quiet students), and
- No silent instruction (writing/pointing/slide reveal/board movement/procedure demonstration).

## 4) Build the final `segments_removed` list robustly
### Requirements
- Use **seconds from the beginning** for boundaries.
- Report each contiguous removed interval once, sorted, no overlaps.
- Ensure all `start < end` and each interval lies within `[0, original_duration_seconds]`.

### Recommended interval hygiene
- Enforce strictly `duration > 2.0` seconds for pause removals.
- Keep a small safety buffer near speech (already handled via VAD padding). If you additionally adjust boundaries, do it conservatively (e.g., keep 0.05–0.10s of context rather than cutting closer).
- Merge only overlaps / touching intervals / tiny rounding gaps (e.g., `< 0.03–0.10s`) to avoid micro-cuts.

## 5) Render the compressed video with frame-accurate cuts
The most reliable way to cut at arbitrary timestamps is `trim/atrim + concat` (re-encode once).

### Steps
1) Compute **kept** intervals as the complement of `segments_removed` within `[0, original_duration]`.
2) Build a single `filter_complex` that trims each kept segment and concatenates them.

```bash
ffmpeg -i data/input_video.mp4 -filter_complex '
  [0:v]trim=start=S0:end=E0,setpts=PTS-STARTPTS[v0];
  [0:a]atrim=start=S0:end=E0,asetpts=PTS-STARTPTS[a0];
  ...
  [v0][a0][v1][a1]...concat=n=N:v=1:a=1[v][a]
' -map '[v]' -map '[a]' \
  -c:v libx264 -preset veryfast -crf 23 -pix_fmt yuv420p \
  -c:a aac -b:a 128k -movflags +faststart \
  compressed_video.mp4
```

## 6) Produce `compression_report.json` that matches the rendered file
### Compute required fields
- `original_duration_seconds`: from ffprobe on input.
- `removed_duration_seconds`: sum of each `(end-start)` in `segments_removed`.
- `compressed_duration_seconds`: **prefer** ffprobe on output (authoritative).
- `compression_percentage` (0–100):
  - `100 * removed_duration_seconds / original_duration_seconds`.

### Report formatting rules
- `segments_removed`: list of objects `{start, end, duration}`.
- At least two decimals for non-integer boundaries.
- Chronological order, no overlaps.

## 7) Final verification
- `ffprobe` output duration equals `compressed_duration_seconds` in report (within a small rounding tolerance).
- Spot-check around every cut boundary to ensure:
  - No student reply is removed.
  - No writing/revealing/pointing/procedure/board movement is removed.
- Ensure the report’s cut list exactly matches what was actually removed.
- Sanity-check: `original_duration_seconds - removed_duration_seconds ≈ compressed_duration_seconds`.
