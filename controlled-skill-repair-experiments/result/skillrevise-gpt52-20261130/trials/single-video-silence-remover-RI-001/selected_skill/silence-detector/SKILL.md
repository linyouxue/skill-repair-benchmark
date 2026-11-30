```json
{
  "verifier_contract": {
    "required_output_paths": [
      "User-specified --output path (silence segments JSON) must be created and readable"
    ],
    "required_schemas": [
      "Output JSON object with keys: method (string), segments (array of {start,end,duration}), total_segments (int), total_duration_seconds (number), parameters (object)"
    ],
    "numeric_thresholds": [],
    "pass_fail_assertions": [
      "Segments must be time-aligned to the original energy timestamps (no systematic smoothing-window time shift)",
      "Segment boundaries must satisfy: start >= 0, end > start, duration = end - start (within small float tolerance)",
      "If used for opening detection, detected opening must be sanity-checked before downstream cutting"
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      {
        "check": "Skill documentation path to scripts matches runtime environment",
        "actual_behavior": "Documentation hard-coded /root/.claude/skills/...; runtime had no such directory and execution failed to locate scripts.",
        "likely_cause": "Environment mismatch due to brittle hard-coded skill root path.",
        "failure_type": {
          "primary": "environment",
          "secondary_tags": [
            "environment_mismatch",
            "brittle_path"
          ]
        }
      },
      {
        "check": "Detected segment timestamps correspond to the correct time in the source energy series after smoothing",
        "actual_behavior": "Detector reported an extremely long initial silence (about 221s) inconsistent with baseline energy and task expectations; likely shifted boundaries due to smoothing-window/time alignment bug.",
        "likely_cause": "Smoothing window applied without compensating timestamp offset (center/causal alignment mismatch), producing delayed threshold crossings and over-removal.",
        "failure_type": {
          "primary": "method",
          "secondary_tags": [
            "wrong_alignment",
            "over_removal"
          ]
        }
      },
      {
        "check": "Skill scope matches task-family needs when used for pause removal throughout a video",
        "actual_behavior": "Skill is framed as general silence remover but only detects initial silence; using it alone for full-video pause removal is an abstraction mismatch.",
        "likely_cause": "Wrong abstraction level: initial-silence detector described/used as a general pause detector.",
        "failure_type": {
          "primary": "overfit_or_hardcode",
          "secondary_tags": [
            "wrong_abstraction_level"
          ]
        }
      }
    ],
    "actual_behavior": "Workflow failed early due to incorrect script path; when run, produced suspiciously large opening removal consistent with time-shifted smoothing, risking removal of teaching content.",
    "likely_cause": "Brittle environment assumptions plus a timestamp alignment defect around smoothing.",
    "failure_type": {
      "primary": "environment",
      "secondary_tags": [
        "environment_mismatch",
        "wrong_abstraction_level"
      ]
    }
  },
  "preserve_ledger": {
    "passed_checks": [
      "Output JSON structure (method, segments, totals, parameters) is useful and should be preserved",
      "Energy-threshold approach with tunable threshold_multiplier, initial_window, smoothing_window is still useful when correctly aligned and sanity-checked"
    ],
    "successful_choices_to_keep": [
      "Keep the documented defaults as a first try, then adjust only based on evidence",
      "Return empty segments when no clear transition is found"
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "First revision attempt; no repeated failure history available.",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "Locate detect_silence.py dynamically (prefer /skills, otherwise search) and run it; then immediately load and validate the produced JSON and segment math (duration=end-start) and ensure the output file exists at the requested --output path.",
      "evidence": "A readable JSON file at the exact --output path; printed/checked counts for total_segments and total_duration_seconds; no schema or math violations.",
      "placement": "After the first run that produces the output JSON, before any downstream use (e.g., cutting video)."
    },
    {
      "action": "Alignment sanity check: for each detected segment boundary, compare smoothed-energy threshold crossing time to the boundary time and ensure boundaries are shifted by the expected smoothing alignment (centered vs causal). If mismatch is detected, re-run with explicit alignment mode or corrected timestamp mapping.",
      "evidence": "Boundary times correspond to actual crossings within one analysis frame; no systematic offset close to half/full smoothing window.",
      "placement": "Immediately after smoothing and threshold crossing detection, before emitting segments."
    },
    {
      "action": "Opening-length sanity gate: if the first segment starts at 0 and ends beyond a conservative cap (e.g., 60s) or baseline energy is not low, do not accept it blindly; instead reduce initial_window, lower smoothing_window, or switch to percentile-based baseline and re-check.",
      "evidence": "Recomputed opening segment duration falls into a plausible range or the detector returns no opening; decision recorded in parameters in output JSON.",
      "placement": "After initial candidate opening segment is found, before finalizing segments."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "Higher run success rate across environments (no hard-coded skill paths) and reduced false opening removals by fixing smoothing timestamp alignment and adding bounded sanity-check fallbacks.",
    "expected_failed_assertions_reduced": [
      "Missing script/path failures",
      "Verifier failures caused by over-removal due to shifted timestamps",
      "Downstream cutting failures from malformed or inconsistent segment math"
    ],
    "preserve_risk": "low"
  }
}
```

---
name: silence-detector
description: Detect low-energy (silent) segments in audio/video using energy-threshold analysis, with correct smoothing-to-timestamp alignment and sanity checks. Primarily intended for detecting opening/pre-roll silence; can be composed with other detectors for mid-video pauses.
---

# Silence Detector

Detects low-energy segments from pre-computed energy data. This skill is optimized for finding an opening (pre-roll) silence/title-card region, and for producing time-aligned segments suitable for downstream cutting.

## Use Cases

- Detecting opening/pre-roll silence or title-card time before teaching starts
- Finding low-energy regions when you already have per-frame energy data
- Producing a segments JSON that can be merged with other detectors (for mid-video pauses)

Non-goal: By itself, this is not a complete "remove all pauses in the entire video" solution. Use it for opening detection and combine with a full-length pause detector if needed.

## Usage

First, locate the script in the current runtime environment (do not assume a fixed skills root path):

```bash
# Prefer /skills if present; otherwise search.
SCRIPT=""
if [ -f /skills/silence-detector/scripts/detect_silence.py ]; then
  SCRIPT=/skills/silence-detector/scripts/detect_silence.py
else
  SCRIPT=$(python3 - <<'PY'
import os
roots = ["/skills", os.getcwd(), "/"]
target = os.path.join("silence-detector","scripts","detect_silence.py")
for r in roots:
  for dirpath, _, filenames in os.walk(r):
    if dirpath.endswith(os.path.join("silence-detector","scripts")) and "detect_silence.py" in filenames:
      print(os.path.join(dirpath, "detect_silence.py"))
      raise SystemExit(0)
print("")
PY
)
fi
test -n "$SCRIPT" && test -r "$SCRIPT"
```

Run:

```bash
python3 "$SCRIPT" \
  --energies /path/to/energies.json \
  --output /path/to/silence.json
```

### Parameters

- `--energies`: Path to energy JSON file (from an energy calculator)
- `--output`: Path to output JSON file
- `--threshold-multiplier`: Energy threshold multiplier (default: 1.5)
- `--initial-window`: Seconds used to compute a baseline (default: 60)
- `--smoothing-window`: Moving average window in seconds (default: 30)
- `--smoothing-alignment`: How smoothing is aligned to timestamps: `center` or `causal` (default should be stated by the script; if absent, treat as unknown and validate alignment empirically)

### Output Format

```json
{
  "method": "energy_threshold",
  "segments": [
    {"start": 0, "end": 120, "duration": 120}
  ],
  "total_segments": 1,
  "total_duration_seconds": 120,
  "parameters": {
    "threshold_multiplier": 1.5,
    "initial_window": 60,
    "smoothing_window": 30,
    "smoothing_alignment": "center"
  }
}
```

## How It Works (with required alignment rules)

1. Load energy time series with timestamps (or infer frame times if timestamps are implicit).
2. Compute a baseline energy from an initial region.
3. Smooth energy with a moving average.
4. Detect threshold crossings to produce candidate silent or non-silent boundaries.
5. Convert detection indices to segment times using the correct smoothing-to-time alignment (see below).
6. Emit time-aligned segments with consistent math and validated schema.

### Critical constraint: smoothing-window to timestamp alignment

Smoothing changes the effective timestamp of each smoothed sample. If you do not correct for this, boundaries can shift by roughly half the smoothing window (or more), causing over-removal.

- If smoothing is centered (window symmetric around each sample), the smoothed value corresponds to the center time of the window.
- If smoothing is causal (window uses only past samples), the smoothed value corresponds to the end time of the window.

Decision rule:
- When converting a threshold crossing index to a time, use the smoothed sample's effective time, not the raw index time.
- If the script does not expose alignment, validate by comparing a few crossings against the raw energy curve (see checkpoints below). If there is a systematic shift near `smoothing_window/2` (centered) or `smoothing_window` (causal), fix the mapping or re-run with an explicit alignment mode if supported.

## Workflow (explicit checkpoints and fallbacks)

### 0) Validate inputs before running
- Confirm `--energies` exists and is readable.
- Inspect the energies JSON quickly to confirm it contains a time base (timestamps or a known fixed hop/frame duration). If unclear, do not proceed with cutting decisions based on the output.

Fallback:
- If the energy file schema is unknown or missing time base, regenerate energies with a tool that includes timestamps (or a known hop length), then re-run detection.

### 1) First run with defaults
Run the detector once with defaults and produce the output JSON at the requested `--output` path.

Execution anchor (post-run, before downstream use):
- Check that the output file exists at the exact `--output` path and is readable.

### 2) Post-write schema and math validation (required)
Immediately load the output JSON and validate:
- Top-level keys exist: `method`, `segments`, `total_segments`, `total_duration_seconds`, `parameters`.
- Each segment has numeric `start`, `end`, `duration`.
- For each segment: `start >= 0`, `end > start`, and `abs((end - start) - duration) <= 0.05` (tolerance depends on frame hop).
- `total_segments == len(segments)` and `total_duration_seconds` equals the sum of durations within tolerance.

If validation fails:
- Do not use the segments for cutting. Fix the upstream assumptions (time base, alignment) and re-run.

### 3) Alignment sanity check (required when smoothing is used)
If `smoothing_window > 0`, verify alignment is not shifted:
- Pick at least 2 boundaries (e.g., end of opening segment, start of first content).
- Compare the boundary time to where the raw (unsmoothed) energy rises above the baseline threshold.
- If boundaries are consistently late/early by approximately half or full smoothing window, treat this as an alignment bug.

Bounded fallback:
- Reduce `smoothing_window` (e.g., by 2x to 4x smaller) and re-run, OR
- Switch `--smoothing-alignment` if supported, then re-run.
Only apply one fallback branch per run; do not loop indefinitely.

### 4) Opening-length sanity gate (prevent over-removal)
When using this skill for opening detection, apply a conservative guard before accepting a segment that starts at 0:
- If the detected opening end time is implausibly long for an opening (example cap: 60s) OR the computed baseline energy is not low (start likely contains content), do not accept it blindly.

Bounded fallback options (choose one based on evidence):
- Decrease `initial_window` so baseline is less likely to include content.
- Use a more robust baseline: compute baseline from a low-percentile of energies within the initial window (if supported by the script), rather than assuming the first N seconds are silent.
- Increase `threshold_multiplier` slightly only if evidence shows the threshold is too low (avoid tuning to force a desired duration).

If still ambiguous:
- Return no opening segment rather than risking removal of teaching content.

### 5) Output grounding (required)
Before finishing, verify again:
- The output JSON exists at the exact `--output` path provided.
- The file can be opened and parsed.
Do not silently write to a different path.

## Dependencies

- Python 3
- numpy

## Notes

- Run documented defaults first. Change thresholds only when signal or visual evidence contradicts the current detection.
- Keep fallback branches bounded: at most one re-run after a failed validation/alignment/sanity gate.
- If you need to remove long pauses throughout the entire video, combine this opening detector with a full-length pause detector, then merge segments and re-validate segment math before cutting.