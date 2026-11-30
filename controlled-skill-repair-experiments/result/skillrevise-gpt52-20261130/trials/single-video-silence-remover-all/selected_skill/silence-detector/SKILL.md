```json
{
  "verifier_contract": {
    "required_output_paths": [],
    "required_schemas": [
      {
        "name": "silence_segments_json",
        "format": "json",
        "required_keys": ["method", "segments", "total_segments", "total_duration_seconds", "parameters"],
        "segment_item_keys": ["start", "end", "duration"],
        "constraints": [
          "segments is a list",
          "each segment has numeric start < end, duration == end-start",
          "segments are sorted by start and non-overlapping",
          "all times are seconds relative to the input media timeline"
        ]
      }
    ],
    "numeric_thresholds": [],
    "pass_fail_assertions": [
      "If an output path is provided, the JSON file must exist and be readable after generation.",
      "If no silence is detected, emit an empty segments list with totals consistent (0)."
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      {
        "check": "Tool/script existence at hardcoded paths (e.g., /root/.claude/skills/*)",
        "result": "failed",
        "evidence": "python3: can't open file '/root/.claude/skills/audio-extractor/scripts/extract_audio.py': [Errno 2] No such file or directory; filesystem search found 0 matches"
      }
    ],
    "actual_behavior": "Skill instructed running detect_silence.py via hardcoded /root/.claude paths and assumed upstream energies.json from energy-calculator; those artifacts were absent so the pipeline failed early and required ad-hoc workarounds.",
    "likely_cause": "Environment mismatch plus over-specific assumptions about repository layout and availability of upstream tooling and precomputed energy artifacts.",
    "failure_type": {
      "primary": "environment",
      "secondary_tags": ["path", "overfit_or_hardcode", "verification_gap", "wrong_abstraction_level"]
    }
  },
  "preserve_ledger": {
    "passed_checks": [],
    "successful_choices_to_keep": [
      "Energy-threshold approach with smoothing can be effective when correctly aligned to timestamps.",
      "Output includes per-segment start/end/duration plus totals and parameter echoing."
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "No previous revision trace available in this episode.",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "Before running detection, locate the detector script and verify inputs exist: (1) resolve detect_silence.py by searching under the current workspace/repo; (2) verify energies JSON exists and is readable; otherwise switch to the fallback path that computes energies from the input media audio.",
      "evidence": "Found path to detect_silence.py (single resolved path) AND either energies JSON file readable or fallback produced energies JSON; in both cases a final JSON output file exists at the requested --output path and can be loaded as JSON.",
      "placement": "Procedure step 1 (Discovery and validation) and step 6 (Final output verification)."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "Higher successful-run rate across environments by removing hardcoded /root/.claude paths, adding discovery, and adding a bounded fallback to generate energies when upstream artifacts/tools are missing; reduced downstream boundary errors by specifying smoothing/timestamp alignment and validating schema.",
    "expected_failed_assertions_reduced": [
      "Missing tool/script at hardcoded path",
      "Missing or unreadable output JSON",
      "Malformed/unsorted/overlapping segments",
      "Off-by-one or misaligned timestamps caused by smoothing window ambiguity"
    ],
    "preserve_risk": "low"
  }
}
```

---
name: silence-detector
description: Detect low-energy (silent) segments in audio/video using energy-based analysis with explicit timestamp alignment and environment discovery. Use when you need candidate non-content regions (opening silence, long pauses) for downstream trimming.
---

# Silence Detector

Detects silence segments by analyzing short-window energy over time. Supports two modes:
- Use pre-computed energy data if available.
- Fallback: compute energy from the input media audio when energy data is missing.

This skill produces a JSON file of candidate silent segments suitable for downstream merging/trimming.

## Use Cases

- Detecting long pauses (typically > 2s) anywhere in a recording
- Finding an unnecessary opening (often low-energy with static visuals/noise)
- Generating candidate removal segments for a video processor

## Usage

Preferred (when you already have energies):

```bash
python3 detect_silence.py --energies /path/to/energies.json --output /path/to/silence.json
```

If the script is not on your PATH, locate it in the current workspace/repo (do not assume fixed install paths), then run it via its discovered path.

## Parameters

- `--energies`: Path to an energies JSON file (see "Input Energy Schema")
- `--output`: Path to write the silence segments JSON
- `--threshold-multiplier`: Multiplier applied to baseline energy to form the silence threshold (default: 1.5)
- `--initial-window`: Seconds used to estimate baseline energy (default: 60)
- `--smoothing-window`: Smoothing window length in seconds (default: 30)

## Input Energy Schema

This detector expects an energies JSON that can be mapped to timestamps. Before running, validate that the file contains either:
- A list/array of numeric energy samples plus a sample interval (or sample rate), OR
- Explicit timestamps for each energy sample.

If the schema is unknown or missing timestamp metadata, do not guess. Use the fallback route to recompute energies with known windowing so timestamps are well-defined.

## Output Format

```json
{
  "method": "energy_threshold",
  "segments": [
    {"start": 0.0, "end": 120.0, "duration": 120.0}
  ],
  "total_segments": 1,
  "total_duration_seconds": 120.0,
  "parameters": {
    "threshold_multiplier": 1.5,
    "initial_window": 60,
    "smoothing_window": 30,
    "timestamp_alignment": "center"
  }
}
```

## How It Works

1. Load energy time series and map samples to seconds.
2. Compute a baseline energy estimate using the first `initial_window` seconds.
3. Smooth the energy curve using a moving average over `smoothing_window` seconds.
4. Mark ranges where smoothed energy is below (baseline * threshold_multiplier) as silence candidates.
5. Convert candidates to segments with consistent timestamp alignment (see below).

## Timestamp Alignment (Important)

Smoothing introduces an offset if you are not explicit about alignment. This skill uses:
- `timestamp_alignment = "center"`: each smoothed sample is aligned to the center of its smoothing window.

Rule:
- If your raw energy sample at index i represents time t_i, then the smoothed value at i represents the window centered at t_i.
- Segment boundaries must be reported in timeline seconds (start/end), clamped to media duration if known.

If you change alignment in code, you must also change the emitted `parameters.timestamp_alignment` and re-validate boundary correctness.

## Procedure

1. Discovery and validation (before any long computation)
   - Find `detect_silence.py` in the current workspace/repo (search locally). Do not assume hardcoded install locations.
   - Validate inputs:
     - If `--energies` is provided: confirm the file exists and is readable JSON.
     - If required timestamp metadata is missing/ambiguous: stop and use the fallback route to regenerate energies with known windowing.
   - Decide the detection scope:
     - If you only want the opening: later clamp output to a maximum time range (do this downstream; do not silently change detector behavior).

2. Load energies and derive timestamps
   - Parse energies JSON.
   - Derive a monotonic timestamp for each sample in seconds.
   - Checkpoint: timestamps are strictly increasing and the energy array length matches timestamp length.

3. Smooth energies
   - Apply moving average smoothing using `smoothing_window`.
   - Checkpoint: document and use a single alignment convention ("center" recommended). Do not mix edge-aligned windows with center-based timestamps.

4. Compute baseline and threshold
   - Compute baseline using the first `initial_window` seconds (or as many samples as available, if shorter).
   - Threshold = baseline * `threshold_multiplier`.

5. Build silence segments
   - Identify contiguous time ranges where smoothed_energy <= threshold.
   - Convert to segments with:
     - `start < end`
     - `duration = end - start`
     - sorted by start
     - non-overlapping (merge adjacent/overlapping silent runs)
   - Clamp negative times to 0.0.
   - If media duration is known, clamp end times to duration.

6. Final output verification (required)
   - Write JSON to exactly the requested `--output` path.
   - Immediately reload the written file and validate:
     - JSON parses successfully.
     - Required keys exist: method, segments, total_segments, total_duration_seconds, parameters.
     - For every segment: numeric start/end/duration, start < end, duration equals (end-start) within a small tolerance.
     - Segments are sorted and non-overlapping.
     - Totals match: total_segments == len(segments) and total_duration_seconds equals the sum of durations (within tolerance).
   - If any check fails, do not proceed downstream; fix the mapping/alignment or input schema first.

## Fallback Handling (bounded)

If any of the following occurs:
- The detector script cannot be found locally.
- The energies file is missing/unreadable.
- The energies schema lacks timestamp metadata or is ambiguous.

Then do a bounded fallback:
1. Extract audio from the input media using an environment-available tool (commonly ffmpeg). If ffmpeg is unavailable, stop and report the missing tool rather than guessing commands.
2. Compute a new energies JSON with explicit window size and hop size (so timestamp mapping is deterministic).
3. Re-run detection using the regenerated energies.
4. Re-run the final output verification step.

Keep fallback limited to producing a valid energies input; do not turn this skill into an end-to-end video editor.

## Dependencies

- Python 3.x
- numpy

Optional (for fallback energy generation from media):
- ffmpeg (or an equivalent media decoder available in the environment)

## Notes

- This detector is intended to propose candidate silence segments; downstream tools should apply additional rules (minimum pause length, keep teaching content) before removing segments.
- Threshold tuning is content-dependent; always validate results by checking that detected segments align with audible pauses rather than speech.
- Output is designed to be compatible with downstream segment combiners, but you must ensure both tools use the same boundary conventions (seconds, start/end meaning, non-overlap).