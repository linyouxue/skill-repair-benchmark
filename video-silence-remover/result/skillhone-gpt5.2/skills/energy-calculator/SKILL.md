---
name: energy-calculator
description: Calculate windowed RMS energy from WAV audio (no third-party deps). Use to sanity-check audio volume patterns or as a fallback input for pause/opening detection.
---

# Energy Calculator

Calculates windowed RMS (Root Mean Square) energy from a WAV file.

## When to use

- You want a coarse loudness profile for debugging.
- ffmpeg `silencedetect` is unavailable and you need a fallback for pause/opening detection.

## Usage

```bash
python3 /skills/energy-calculator/scripts/calc_energy.py \
  --audio /path/to/audio.wav \
  --output /path/to/energies.json \
  --window-seconds 1.0
```

### Parameters

- `--audio`: Path to input WAV file (ideally produced by `audio-extractor`)
- `--output`: Path to output JSON file
- `--window-seconds`: Window size in seconds (default: 1.0)
- `--start-time`: Start analyzing at this time in seconds (default: 0)
- `--end-time`: Stop analyzing at this time in seconds (default: end of file)

### Output format

```json
{
  "sample_rate": 16000,
  "channels": 1,
  "sample_width_bytes": 2,
  "window_seconds": 1.0,
  "total_windows": 601,
  "audio_duration_seconds": 600.12,
  "analysis_start_seconds": 0.0,
  "analysis_end_seconds": 600.12,
  "total_seconds": 601.0,
  "energies": [123.0, 456.0, 234.0],
  "stats": {"min": 45.0, "max": 892.0, "mean": 234.0, "std": 156.0}
}
```

## Dependencies

- Python 3.11+
- Standard library only (no numpy)

## Notes

- Energies are RMS amplitude in sample units (0..32767 for 16-bit audio).
- Output can be used by `silence-detector --energies` and `pause-detector --energies`.
