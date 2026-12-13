---
name: text-to-speech
description: Produce natural multilingual dubbing from a reference script, with neural voice preflight, SRT-anchored speech, BS.1770 mastering, intact video, and a measured report.
---

# Natural speech for video dubbing

Treat **the voice performance and the media specs as separate acceptance gates**. A synchronized, -23 LUFS render can still be unintelligible, robotic, or missing its last sentence. Mastering cannot fix a bad source take. For a human-quality request, use a native-language neural voice or an approved human recording. **Do not automatically fall back to eSpeak, Open JTalk/HTS, or another low-naturalness voice if the neural provider fails.** Those are useful for scratch timing only. Using eSpeak as a grapheme-to-phoneme frontend for a *neural* model is different from delivering its audio.

## 1. Inspect the inputs and prepare the spoken text

- Use the timing SRT as the sole source of placement anchors. Read all source and target cues with their text intact; the window track may have only dummy labels. Match/remap text to windows by cue times. Use the target locale for voice selection, and the appropriate language codes (e.g. `en`, `ja`) for reporting. Check `ffprobe` for container **and picture-stream** start time/duration before fitting speech.
- Prefer the supplied reference wording. Check it against the original for truncated ASR fragments, missing clauses, and mistranslations. If explicitly asked to read it verbatim, keep the words and adjust only pronunciation/prosody; otherwise, repair clearly incomplete reference text from the original while retaining its terminology and register. For example, a fragment equivalent to “so under no circumstances…” needs the actual prohibition from the source, not a long silence. Keep consequential final lines; don't cut them just to fit. `target_text` in the report must match what the take actually says.
- Use sentences and breath groups, not arbitrary character cuts. Aim for the original speaking beats and tone: a warning may switch from a neutral announcement to a short, emphatic aside. Let punctuation carry that rhythm, verify readings of names/numbers/kanji, and use a pronunciation override when needed. Audition full sentences, not individual words spliced together.
- Create `spoken.srt` with one reviewed target cue per timing window. Use the same timings and order as the timing SRT. For rendering, make one UTF-8 text file per cue containing only the spoken text (no index/timecodes).

## 2. Prove the voice works before building the full dub

**Start with a short native-language synthesis test and decode it.** An installed library, returned voice list, cached main checkpoint, or HTTP 200 is not evidence of playable speech. Use a bounded timeout for network operations. A provider failure is a cue to switch to another high-quality path, not to proceed with robotic audio.

### Local neural: Kokoro v1 (CPU is fine)

- Use the task Python/venv (check `which python`, `python -m pip show kokoro misaki`). For a fresh Japanese setup, install `kokoro==0.9.4`, `misaki[ja]==0.9.4` and `soundfile` in that environment if needed. Standard Japanese `KPipeline(lang_code='j', ...)` uses the Cutlet/UniDic frontend (fugashi + unidic-lite, plus jaconv and mojimoji); it does **not** require the separate Open JTalk dictionary at inference. Other languages need the corresponding frontend; use another engine if unsupported.
- Check all three assets from [hexgrad/Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M): `config.json`, `kokoro-v1_0.pth`, and the **separate** matching `voices/<voice>.pt`. A cache with config and weights but no voice pack cannot synthesize a valid take. Japanese voice choices include `jm_kumo` (male) and `jf_alpha` (female); choose by delivery and pronunciation, not by a fixed gender. Never use the English default for Japanese or invent embeddings to replace a missing pack.
- The bundled [render_kokoro.py](scripts/render_kokoro.py) reads cached assets without networking by default. With `--fetch`, it downloads only missing public assets, not the script or source audio. In a connected setup, stage the assets before moving offline; a local cache or `--model-dir` can supply weights/config and `voices/VOICE.pt`. Add `--voice-pack /path/VOICE.pt` to reuse a matching standalone pack. If using the matching [kokoro-onnx v1.0 release](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0) voice archive, use `--voice-archive /path/voices-v1.0.bin` with the v1.0 config/weights; do not mix model versions. Use only trusted model files.

```bash
SKILL=/work/skills/text-to-speech  # Set to this skill's actual directory when relocated.
WORK=$(mktemp -d)
mkdir -p "$WORK/raw"
python "$SKILL/scripts/render_kokoro.py" --lang ja --voice jm_kumo \
  --smoke --out "$WORK/voice_probe.wav"
# If only an asset is missing and the network is permitted, repeat once with --fetch.
# Alternatively stage the missing asset and pass --voice-pack/--model-dir as needed.
ffprobe -v error -show_entries stream=sample_rate,channels,duration "$WORK/voice_probe.wav"
# After creating and reviewing $WORK/seg_0.txt:
python "$SKILL/scripts/render_kokoro.py" --lang ja --voice jm_kumo \
  --text-file "$WORK/seg_0.txt" --out "$WORK/raw/seg_0.wav"
```

The script reports the phonemes and writes **native 24 kHz mono float PCM**. A newline separates self-contained utterances with a short configurable pause; start with a continuous take if it fits the model length so it retains sentence prosody. Ensure every line is rendered and every word is understood. Use the same voice across one speaker's cues. For long cues, split at sentence ends and audition the seams.

### Other high-quality routes

- If a working, authorized neural service is available, select a native voice and render its test sentence (e.g. `ja-JP-KeitaNeural` / `ja-JP-NanamiNeural` for Edge when listed). If using Edge, an old installed client can give a 403 before synthesis; try the current supported `edge-tts` release in the task environment and one bounded probe, not repeated calls with the same failing version. A persistent handshake/403 or blocked network means switch providers. Official Azure Speech or another supported TTS API is an option when credentials, language support, and script transfer are authorized. Do not send the source video/audio to test a provider.

```bash
# Optional connected probe; sends only the sample sentence.
python -m pip install --upgrade edge-tts
timeout 25s edge-tts --voice ja-JP-KeitaNeural \
  --text 'こんにちは。よろしくお願いします。' --write-media "$WORK/voice_probe.mp3"
```

- For any provider, prefer WAV/PCM if available; if the service returns MP3, save as MP3 and decode **once** to float WAV for editing. Check actual sample rate with `ffprobe`, don't relabel samples. For a human take, use clean close-miked VO with room for delivery and fades.
- If network and native voice assets are both unavailable, ask for a local voice pack/model or a target-language recording. If a draft is useful, clearly label it as such and keep it out of the requested final paths. Do not claim human-level audio without a suitable take. A predicted MOS, if available, is only an advisory check; it isn't listening or evidence of text accuracy.

## 3. Fit for performance first, then master and place

1. Render at neutral speed; measure the **active speech span** after removing only engine priming/edge silence. Container duration is not a proxy for speech onset or release. Preserve initial unvoiced consonants, natural clause gaps and the last syllable. Listen against picture if playback is possible. In a shell-only environment, inspect loudness, decoded waveform and silence boundaries, and use target-language ASR if available as an intelligibility cross-check. Say which checks you actually performed.
2. If the take is more than ~10% off, re-render with a modest native speed change and review the script/pauses. A too-short cue with several seconds of end pad isn't a synchronized performance; allocate natural pauses between clauses rather than padding dead air or slowing excessively. A too-long take needs shorter spoken phrasing or a better-paced read, **not** `atrim` through words. After the take fits naturally, use one small pitch-preserving correction (`atempo` near 1) as needed. Fade only in the quiet margins (a few ms); 50 ms fades over the first/last phonemes can swallow consonants. Use a gentle ~20–30 Hz high-pass only for DC/rumble; don't add aggressive EQ or dynamics to a clean render.
3. Place from time zero using `round(window_start_sec * 48000)` samples. Render the program to the picture duration without moving anchors. If a window end is slightly beyond picture, fit the speech to the actual picture end and preserve the **original** window in the report. If that makes the ±0.2 s end tolerance impossible, surface the conflict instead of falsifying timestamps, re-timing the picture, or cutting speech. Check onset within 10 ms and release within 0.2 s, not just that the padded clips have ideal lengths.
4. On final mono audio, meter with BS.1770-style integrated gating and true peak (`loudnorm`/`ebur128`); use **-23 LUFS integrated** when requested by the spec/example and **≤ -1.5 dBTP** as a ceiling (not a peak to maximize). BS.1770-4 defines measurement, not the -23 target. Prefer measured constant gain when true peak permits, otherwise two-pass `loudnorm` and remeasure. No `measure_only` option: use `loudnorm=I=-23:TP=-1.5:LRA=11:print_format=json` with `-f null -` and read `input_i` and `input_tp` from stderr. Normalize after timing edits; a new resampling/mix/encode requires final verification. Do not enable `dual_mono` unless the delivery specification explicitly calls for it.

## 4. Deliver and verify

Use [master_dub.py](scripts/master_dub.py) for non-overlapping SRT windows, one raw WAV `seg_N.wav` per window, source and spoken cues in window order. It needs FFmpeg/FFprobe, NumPy and SoundFile. The helper rejects gross duration mismatches and does not silently trim active speech. It writes 48 kHz mono 24-bit WAVs, replaces the source audio with 48 kHz mono AAC while stream-copying the picture, and measures the mux. For special mixing requirements or overlapping speakers, prepare a reviewed mix separately and use the same delivery checks. Avoid `-shortest` (can drop original frames); build a finite PCM timeline before muxing.

```bash
python "$SKILL/scripts/master_dub.py" \
  --video /root/input.mp4 --windows /root/segments.srt \
  --source /root/source_text.srt --spoken "$WORK/spoken.srt" \
  --target-language-file /root/target_language.txt --source-language en \
  --raw-dir "$WORK/raw" --out-dir /outputs
```

Use the requested paths (`tts_segments/seg_0.wav`, `dubbed.mp4`, `report.json` in this example). `placed_start_sec` and `placed_end_sec` are the sample positions of the placed, fitted clip; also check real speech boundaries independently so padding cannot hide a sync miss. `drift_sec = placed_end_sec - window_end_sec` (signed), `tts_duration_sec` is the length of the delivered WAV, and `duration_control` is `rate_adjust`, `pad_silence`, or `trim` (quiet margin only). Probe the **final** MP4 for `new_duration_sec`, sample rate/channels; measure its decoded audio for `measured_lufs`. The example report is a schema, not a source of measurements.

Verify that the decoded MP4 contains only the intended dub, that tail/last words are present, and that the encoded audio didn't delay the anchor. Confirm the picture stream payload is unchanged (compare `ffmpeg -v error -i FILE -map 0:v:0 -c:v copy -f streamhash -` for input/output) and confirm timing/frames with `ffprobe`. Keep experiments and failed takes outside `/outputs`.
