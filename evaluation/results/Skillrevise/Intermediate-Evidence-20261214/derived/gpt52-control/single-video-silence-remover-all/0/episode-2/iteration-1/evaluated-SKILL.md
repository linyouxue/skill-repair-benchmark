```json
{
  "verifier_contract": {
    "required_output_paths": [],
    "required_schemas": [
      {
        "artifact": "pauses.json",
        "schema": {
          "type": "object",
          "required": ["method", "segments", "total_segments", "total_duration_seconds", "parameters"],
          "properties": {
            "method": {"type": "string"},
            "segments": {
              "type": "array",
              "items": {
                "type": "object",
                "required": ["start", "end", "duration"],
                "properties": {
                  "start": {"type": "number"},
                  "end": {"type": "number"},
                  "duration": {"type": "number"}
                }
              }
            },
            "total_segments": {"type": "integer"},
            "total_duration_seconds": {"type": "number"},
            "parameters": {"type": "object"}
          }
        }
      }
    ],
    "numeric_thresholds": [
      "min_duration defaults to 2 seconds for long-pause removal use cases"
    ],
    "pass_fail_assertions": [
      "Segments are within [0, media_duration_seconds] when duration is known",
      "Segments are non-overlapping and sorted by start time",
      "Each segment has duration ~= end - start (within rounding tolerance)",
      "Output JSON is parseable and matches required keys/types"
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      {
        "check": "Opening and pauses sufficiently detected without ad-hoc method switching",
        "evidence": "opening_end 0 opening_removed None; segments 1 total_removed 6.0; later switched to ffmpeg silencedetect and manual sweeps",
        "impact": "Missed required removals; unstable behavior across videos"
      },
      {
        "check": "Tool/environment alignment for command execution",
        "evidence": "Cannot execute multiple commands at once; required reruns",
        "impact": "Wasted time and increased failure risk"
      },
      {
        "check": "Downstream arithmetic consistency support",
        "evidence": "orig-(comp+removed)= -0.057369s mismatch; strict verifier expected consistency",
        "impact": "Final report rejection risk"
      }
    ],
    "actual_behavior": "Pause detection relied on underspecified local threshold semantics and defaults that did not generalize to the audio characteristics; when misses occurred, execution fell back to unrelated tools with manual threshold sweeps and lacked robust validation gates for segment conventions and downstream math consistency.",
    "likely_cause": "Wrong abstraction level and missing environment-grounded calibration/validation: threshold_ratio not tied to the energy extraction definition; no bounded auto-calibration; unclear segment boundary conventions and rounding; no explicit anchors to verify pause coverage and JSON integrity before downstream use.",
    "failure_type": {
      "primary": "method",
      "secondary_tags": ["environment_mismatch", "verification_gap", "overfit_or_hardcode"]
    }
  },
  "preserve_ledger": {
    "passed_checks": [
      "Provides a structured JSON output with segments and summary fields",
      "Uses a local context method (windowed) to adapt to varying speaker volume",
      "Supports start-time skipping"
    ],
    "successful_choices_to_keep": [
      "Keep min_duration default at 2 seconds (task-family aligned for long pauses)",
      "Keep sliding-window local average approach as one detection mode",
      "Keep output fields: method, segments, total_segments, total_duration_seconds, parameters"
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "Run pause detector, then immediately validate output JSON is parseable and segments are sorted, non-overlapping, within media duration (if provided), and durations match (end-start) within tolerance; if validation fails, do not proceed and re-run with adjusted parameters or fallback mode.",
      "evidence": "python -c JSON load succeeds; printed counts; any invalid segment triggers non-zero exit or explicit error message; total_duration_seconds recomputed matches sum of segment durations within tolerance.",
      "placement": "After initial detect_pauses.py invocation and before any downstream segment merging/cutting."
    },
    {
      "action": "If detected total pause duration is implausibly small or zero, run bounded auto-calibration sweep for threshold_ratio (and optionally window_size) and select the first setting that passes plausibility gates; otherwise escalate to fallback using an alternate detector if available (e.g., ffmpeg silencedetect) but still emit the same segment schema and re-validate.",
      "evidence": "A short table of candidate parameters and resulting total pause duration/segment count; a chosen parameter set recorded in output parameters.",
      "placement": "Immediately after the validation anchor when coverage gates fail."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "More reliable pause detection across varied audio by grounding threshold semantics, adding bounded auto-calibration, and enforcing segment/schema/coverage validation gates before downstream processing.",
    "expected_failed_assertions_reduced": [
      "Missing/empty pauses due to mismatched thresholds",
      "Invalid/overlapping/out-of-range segments",
      "Downstream report math inconsistencies caused by unclear boundary/rounding conventions",
      "Tool failures from incompatible multi-command instructions"
    ],
    "preserve_risk": "low"
  }
}
```

---
name: pause-detector
description: Detect pauses and silence in audio by comparing short-time energy to a local baseline, with bounded auto-calibration and strict segment validation for downstream cutting/reporting.
---

# Pause Detector

Detects pauses and low-energy segments using local dynamic thresholds on pre-computed energy data. This skill is designed to produce stable, cut-ready time segments (in seconds) and to fail fast when inputs, parameters, or outputs are inconsistent.

## Use Cases

- Detecting natural pauses in lectures
- Finding board-writing silences
- Identifying breaks between sections
- Producing cut candidates for a downstream "remove pauses/opening" pipeline

## Usage

```bash
python3 /root/.claude/skills/pause-detector/scripts/detect_pauses.py \
  --energies /path/to/energies.json \
  --output /path/to/pauses.json
```

## Inputs and Assumptions (must verify before relying on results)

This detector assumes the energies file represents short, consecutive time windows over the full audio timeline.

Before running, confirm:
- The energies JSON exists and is readable.
- Energies correspond to uniform time steps (for example, 0.5s or 1.0s windows). If the energy producer provides a "window_seconds" or similar field, use it to interpret time mapping.
- Energies are non-negative and not all identical (flat signals break local baselines).

If you cannot confirm the time step from the file, treat detected timestamps as approximate and require downstream measurement/validation before cutting.

## Parameters

- `--energies`: Path to energy JSON file (from an energy calculator step)
- `--output`: Path to output JSON file
- `--start-time`: Start analyzing from this second (default: 0). Use to skip known non-teaching lead-in only if you have evidence.
- `--threshold-ratio`: A value in (0, 1). Marks a window as "pause-like" when:
  energy[t] < local_baseline[t] * threshold_ratio
  Lower values are more aggressive (more removals). Higher values are more conservative.
- `--min-duration`: Minimum pause duration in seconds (default: 2). For "long pause removal" workflows, keep this at 2 unless you have explicit requirements.
- `--window-size`: Local baseline window size in seconds (default: 30). Larger windows smooth more but can miss short local changes.

Strict constraints:
- Do not set threshold_ratio outside [0.05, 0.95].
- Do not set window_size below 5 seconds for lecture audio unless you have validated it reduces false positives.
- Never rely on a single parameter guess when the detected pause total duration is near zero; use the bounded calibration workflow below.

## Output Format

```json
{
  "method": "local_dynamic_threshold",
  "segments": [
    {"start": 610.0, "end": 613.0, "duration": 3.0},
    {"start": 720.0, "end": 724.0, "duration": 4.0}
  ],
  "total_segments": 11,
  "total_duration_seconds": 28.0,
  "parameters": {
    "threshold_ratio": 0.5,
    "window_size": 30,
    "min_duration": 2,
    "start_time": 0
  }
}
```

Segment convention (must be consistent across the pipeline):
- `start` and `end` are in seconds from the start of the media.
- Segments are half-open: [start, end). Duration is end - start.
- Segments must be sorted by start time and non-overlapping.
- Values may be fractional seconds; downstream cutters must handle this consistently.

## Workflow (with checkpoints and decision points)

1. Validate inputs (checkpoint)
   - Confirm energies file exists and is JSON parseable.
   - If the energies file includes a time step (for example, "window_seconds"), record it for later reasoning. If not available, proceed but treat results as approximate.

2. Run detection with baseline parameters
   - Use defaults first unless you have evidence they are unsuitable for this audio.

3. Validate output segments immediately (mandatory checkpoint; do not skip)
   - Parse the output JSON you just wrote.
   - Assert:
     - Required keys exist: method, segments, total_segments, total_duration_seconds, parameters.
     - segments are sorted and non-overlapping.
     - Each segment has end > start and duration ~= (end - start) within a small tolerance (for example, 0.01s).
   - If media duration is known (from a probe step in the caller), assert all segments are within [0, duration].

   Example single-command validator (adjust paths):
   ```bash
   python3 -c "import json,sys; p=sys.argv[1]; d=json.load(open(p)); seg=d['segments']; \
assert isinstance(seg,list); \
assert all(s['end']>s['start'] for s in seg); \
assert all(seg[i]['start']<=seg[i+1]['start'] for i in range(len(seg)-1)); \
assert all(seg[i]['end']<=seg[i+1]['start'] for i in range(len(seg)-1)); \
tol=0.02; \
assert all(abs((s['end']-s['start'])-s['duration'])<=tol for s in seg); \
print('ok', len(seg), sum(s['duration'] for s in seg))" /path/to/pauses.json
   ```

4. Coverage plausibility gate (decision point)
   - If total_segments == 0 OR total_duration_seconds is implausibly small for the task (for example, less than min_duration), do not proceed as if pauses were detected.
   - Trigger bounded auto-calibration (next step).

5. Bounded auto-calibration (fallback-after-tool-failure style, but within this method)
   - Try a small, fixed sweep of threshold_ratio values from conservative to more aggressive, stopping at the first plausible result:
     - Example candidate ratios: 0.6, 0.5, 0.4, 0.35, 0.3 (do not extend unbounded).
   - Keep window_size fixed initially; only if all ratios fail, try one alternate window_size (for example, double it) and re-sweep once.
   - After each run, re-apply the validation checkpoint and the plausibility gate.
   - Record the chosen parameters in the output parameters field.

   If all bounded attempts fail, stop and return an explicit failure to the caller. Do not silently switch to unrelated methods without reporting it.

6. Optional alternate detector integration (only when available and requested by caller)
   - If the environment provides a known alternate silence detector tool, it may be used as a last resort, but:
     - Output must still conform to this skill's segment schema and conventions.
     - Run the same validation checkpoint on produced segments.

## Notes

- This skill produces candidate removal segments; downstream steps must merge/clip segments carefully and should re-measure the resulting media duration rather than assuming arithmetic will be exact after encoding/trimming.
- Use --start-time only when you have evidence of a non-teaching lead-in; otherwise it can hide failures to detect the opening.
- Preserve pauses whose duration equals `--min-duration`; the duration threshold is inclusive.