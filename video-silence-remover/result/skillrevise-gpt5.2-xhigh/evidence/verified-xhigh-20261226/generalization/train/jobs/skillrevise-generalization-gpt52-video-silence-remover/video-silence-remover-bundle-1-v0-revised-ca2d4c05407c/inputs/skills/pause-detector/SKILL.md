```REVISION_TRACE_JSON
{
  "verifier_contract": {
    "required_output_paths": [
      "compressed_video.mp4",
      "compression_report.json"
    ],
    "required_schemas": [
      {
        "path": "compression_report.json",
        "format": "json",
        "required_fields": [
          "original_duration_seconds",
          "compressed_duration_seconds",
          "removed_duration_seconds",
          "compression_percentage",
          "segments_removed"
        ],
        "segments_removed_entry_fields": [
          "start",
          "end",
          "duration"
        ]
      }
    ],
    "numeric_thresholds": [
      {
        "name": "min_pause_duration_seconds",
        "value": 2.0,
        "notes": "Remove uninterrupted pauses longer than 2 seconds"
      },
      {
        "name": "endpoint_match_tolerance_seconds",
        "value": 0.35,
        "notes": "Reference cut matches when both endpoints within tolerance"
      },
      {
        "name": "compression_percentage_range",
        "min": 0,
        "max": 100
      },
      {
        "name": "timestamp_precision",
        "notes": "Use at least two decimal places for non-integer boundaries"
      }
    ],
    "pass_fail_assertions": [
      "Outputs exist in the working directory at the required paths",
      "segments_removed is chronological, non-overlapping, and each contiguous cut is reported once",
      "Reported cut list must agree with the delivered media timeline"
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      {
        "check": "Skill script path validity",
        "evidence": "python3: can't open file '/root/.claude/skills/...': No such file or directory",
        "impact": "Tooling failed until manual path discovery",
        "likely_cause": "Hard-coded, environment-specific paths"
      },
      {
        "check": "Sub-second boundary precision for cuts",
        "evidence": "pause-detector output segments had integer-second start/end from 1s energy bins",
        "impact": "Boundaries unlikely to meet tight endpoint tolerance without refinement",
        "likely_cause": "Detector operates at coarse temporal resolution and skill lacked a required refinement step"
      },
      {
        "check": "Avoid extra/missed cuts by validating 'no teaching activity' (A/V)",
        "evidence": "Segments labeled as pauses sometimes had substantial energy; a detected silence interval contained a slide change; verifier showed many extra_cut failures and missed references",
        "impact": "Over-cutting and missing splits around brief instructional events",
        "likely_cause": "Audio-only proxy treated as removal decision; no mandatory A/V validation or split logic"
      }
    ],
    "actual_behavior": "Workflow relied on a hard-coded skill install path, produced many coarse audio-only pause candidates, then switched to a global ffmpeg silencedetect threshold with minimal visual checking; mixed-activity intervals were skipped wholesale rather than split, leading to verifier extra and missed cuts.",
    "likely_cause": "Primary: method/abstraction mismatch (pause detection used as cut decision without A/V validation and without sub-second refinement). Secondary: environment mismatch from hard-coded script paths and missing visual tooling. Selected repair principles applied: (1) fallback-after-tool-failure to add path/tool discovery and bounded ffmpeg-only fallback; (2) input-schema-validation to enforce sorted non-overlapping segments with decimal timestamps and post-write reload checks; (3) trigger-noninterference to narrow the skill to proposing candidates only and require a validation gate before any cutting, reducing harmful over-triggering. These repairs preserve the useful local-dynamic-threshold candidate generation while preventing false certainty.",
    "failure_type": {
      "primary": "method",
      "secondary_tags": [
        "environment_mismatch",
        "path",
        "verification_gap",
        "over_generality",
        "false_certainty"
      ]
    }
  },
  "preserve_ledger": {
    "passed_checks": [
      "Local dynamic thresholding is useful for proposing candidates under varying speaker volume",
      "Grouping consecutive low-energy windows and filtering by minimum duration"
    ],
    "successful_choices_to_keep": [
      "Use ffmpeg silencedetect as a boundary refiner (not as the sole selector)",
      "Use a visual-change check to prevent cutting obvious slide/scene changes (but require multi-sample validation and splitting)"
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "First revision attempt; no consecutive repeated primary failures recorded.",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "Discover detect_pauses.py location (workspace then shared skill dirs) and run `python3 <path> --help` before using it.",
      "evidence": "Help/usage text prints and exit code is 0; otherwise the skill switches to the bounded ffmpeg-only fallback.",
      "placement": "Workflow Step 0 (Preflight)"
    },
    {
      "action": "After writing the candidate JSON, reload it and assert `segments` is a list of {start,end} with start < end.",
      "evidence": "A short Python check prints `OK <n>`; failure aborts before any downstream cutting.",
      "placement": "Immediately after Step 1 (Generate candidate pauses)"
    },
    {
      "action": "For each candidate, run a local-window refinement (e.g., ffmpeg silencedetect around the candidate) and require `silence_start`/`silence_end` evidence before accepting refined boundaries.",
      "evidence": "ffmpeg output contains at least one silence_start and silence_end within the analyzed window; otherwise the segment is kept or sent to manual review.",
      "placement": "Step 3 (Refine boundaries) before adding to final cut list"
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "More robust execution (no hard-coded paths), fewer extra cuts via conservative A/V validation and candidate-only framing, and higher endpoint accuracy via mandatory sub-second refinement.",
    "expected_failed_assertions_reduced": [
      "extra_cut_* (false-positive removals)",
      "reference_* misses caused by coarse boundaries or failure to split mixed-activity intervals"
    ],
    "preserve_risk": "low"
  }
}
```

---
name: pause-detector
description: Detect low-audio-energy regions from an energy trace and produce candidate pause segments. For lecture shortening, treat output as candidates only and require sub-second boundary refinement plus audio+video validation before cutting.
---

# Pause Detector

Detect pauses and low-energy segments using local dynamic thresholds on pre-computed energy data. Unlike global threshold methods, this compares energy to surrounding context, which helps when speaker volume varies.

Important: For editing tasks, detector output is a candidate list, not an auto-cut list. Always refine boundaries to sub-second precision and validate that there is no teaching activity in BOTH audio and video before removing anything.

## Use Cases

- Proposing candidate pauses in lectures, board-writing lulls, or breaks between sections.
- Building a "segments to review" list before creating cut points.

## Usage

### 0) Preflight (validate environment and inputs)

- Confirm the energy JSON exists and is readable.
- Locate the detector script in the current environment (do not assume a fixed install path).

Execution anchor (script discovery):
- Action: Find and sanity-check the script:
  1. Search your workspace first, then any shared skill directory your environment provides (often `/skills`).
  2. Run `python3 <detect_pauses.py> --help`.
- Expected evidence: Help text prints; if not, use the ffmpeg-only fallback below.

### 1) Generate coarse candidates

```bash
python3 <DETECT_PAUSES_PY> \
  --energies <ENERGIES_JSON> \
  --output <CANDIDATES_JSON> \
  --start-time <START_SECONDS> \
  --min-duration <MIN_PAUSE_SECONDS>
```

Execution anchor (post-write schema check):
- Action: Reload `<CANDIDATES_JSON>` and assert it is usable.
- Expected evidence: Prints `OK <n>` and no assertion errors.
- Example:
```bash
python3 - <<'PY'
import json,sys
d=json.load(open(sys.argv[1]))
segs=d.get("segments",[])
assert isinstance(segs,list)
for s in segs:
    a=float(s["start"]); b=float(s["end"])
    assert a < b
print("OK", len(segs))
PY
<CANDIDATES_JSON>
```

### ffmpeg-only fallback (if energies or the script are unavailable)

Use ffmpeg to propose silence candidates, then continue with the same refinement and A/V validation steps below.

- Calibrate a conservative `silencedetect` noise threshold for the file (do not assume a universal dB value).
- Prefer running silencedetect locally per candidate window (Step 3) rather than once globally, to reduce unrelated detections.

## Parameters

- `--energies`: Path to energy JSON file (from an energy calculator).
- `--output`: Path to output JSON file (candidates).
- `--start-time`: Start analyzing from this second (default: 0).
- `--threshold-ratio`: Ratio of local average for low energy (default: 0.5).
- `--min-duration`: Minimum pause duration in seconds (default: 2).
- `--window-size`: Local average window size in seconds (default: 30).

## Output Format

```json
{
  "method": "local_dynamic_threshold",
  "segments": [
    {"start": 610.12, "end": 613.44, "duration": 3.32}
  ],
  "total_segments": 11,
  "total_duration_seconds": 28.00,
  "parameters": {
    "threshold_ratio": 0.5,
    "window_size": 30,
    "min_duration": 2
  }
}
```

## How It Works

1. Load pre-computed energy data.
2. Calculate a local average using a sliding window.
3. Mark windows where energy < local_avg * threshold_ratio.
4. Group consecutive low-energy windows into segments.
5. Filter segments by minimum duration.

## Boundary Refinement and Validation (required before cutting)

Use this when the downstream task requires precise boundaries and/or "no teaching activity" decisions.

1. Absolute-energy safety gate (reduce false positives)
   - Local dips can still contain speech. Before treating a segment as removable, require that its energy is near the file's quiet tail (for example, based on a low percentile of energies).
   - If you cannot set a safe absolute gate, keep the segment for manual review.

2. Refine each candidate to sub-second boundaries
   - Analyze only a small padding window around the candidate start/end and run a higher-resolution method (e.g., ffmpeg silencedetect in that window).
   - Decision:
     - If no continuous silence covers the candidate, do not remove it.
     - If silence is present, set refined start/end from the detected silence boundaries and keep at least two decimal places.

Execution anchor (local refinement):
- Action: Run a local-window silence probe for a candidate interval.
- Expected evidence: ffmpeg prints `silence_start` and `silence_end` inside the probed window; otherwise keep or manually review.

3. Audio+video gate (do not remove if either shows instruction)
   - Audio: listen for any speech (including quiet students). If any is present, keep.
   - Video: sample multiple frames across the interval. If you see writing, pointing, revealing new content, or demonstrations, keep.
   - Mixed intervals: if a brief instructional event occurs inside a largely idle interval, split into sub-intervals around the event and re-run refinement/validation on each.

Practical video sampling without image libraries (ffmpeg + numpy):
- Extract a low-rate, downscaled grayscale frame stream and compute simple frame-difference scores. Treat spikes as "visual activity" that should be kept (or used as split points).
```bash
python3 - <<'PY'
import subprocess, numpy as np, sys
video, start, dur = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
fps = 2
w, h = 320, 180
cmd = [
  "ffmpeg","-hide_banner","-loglevel","error",
  "-ss", str(start), "-t", str(dur), "-i", video,
  "-vf", f"fps={fps},scale={w}:{h}",
  "-f","rawvideo","-pix_fmt","gray","-"
]
raw = subprocess.check_output(cmd)
frames = np.frombuffer(raw, dtype=np.uint8)
if frames.size == 0:
    print("no_frames")
    raise SystemExit(0)
frames = frames.reshape(-1, h, w).astype(np.int16)
diff = np.abs(np.diff(frames, axis=0)).mean(axis=(1,2))
print("mean_diff", float(diff.mean()) if diff.size else 0.0)
print("max_diff", float(diff.max()) if diff.size else 0.0)
PY
<VIDEO> <START_SECONDS> <DURATION_SECONDS>
```

4. Normalize segments for downstream use
   - Sort, de-overlap, and merge overlaps.
   - Recompute duration = end - start.
   - Verify the final JSON is readable from the exact output path you wrote.

## Dependencies

- Python 3
- numpy

Optional (recommended):
- ffmpeg (for sub-second boundary refinement and A/V previews)

## Notes

- This skill proposes candidates; it is intentionally conservative about removal. Default to KEEP when uncertain.
- Avoid hard-coded filesystem assumptions; always discover script locations and validate tool availability before running long pipelines.