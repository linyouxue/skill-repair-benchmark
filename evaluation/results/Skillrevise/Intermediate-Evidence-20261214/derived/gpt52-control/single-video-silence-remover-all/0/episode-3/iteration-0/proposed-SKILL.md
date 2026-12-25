```json
{
  "verifier_contract": {
    "required_output_paths": [
      "Output JSON path provided by caller (must be created at that exact path)"
    ],
    "required_schemas": [
      {
        "name": "segments_json",
        "type": "object",
        "required_keys": ["segments"],
        "segments_item_schema": {
          "required_keys": ["start", "end"],
          "optional_keys": ["duration"],
          "types": {
            "start": "number",
            "end": "number",
            "duration": "number"
          },
          "constraints": ["start >= 0", "end > start"]
        }
      }
    ],
    "numeric_thresholds": [
      "merge_gap_seconds: default 0.0 (merge overlaps and exact adjacency); caller may increase slightly if upstream detectors produce tiny gaps due to rounding"
    ],
    "pass_fail_assertions": [
      "All input files must be readable JSON with a top-level segments array",
      "Output segments must be sorted, non-overlapping after merge, and have consistent durations",
      "Output file must exist and be readable at the exact --output path"
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      "Documented invocation path was invalid in the runtime environment (/root/.claude/skills/... missing)",
      "Merge/overlap convention required by downstream was underspecified, causing integration failures"
    ],
    "actual_behavior": "Skill instructions pointed to a non-existent absolute script path and only described concatenation/sort, not the required interval normalization/merge behavior.",
    "likely_cause": "Environment mismatch from hard-coded paths plus wrong abstraction level: missing explicit merge contract (overlap/adjacency, boundary conventions, gap tolerance) and missing validation anchors to ensure downstream compatibility.",
    "failure_type": {
      "primary": "environment",
      "secondary_tags": ["path", "method", "verification_gap", "overfit_or_hardcode"]
    }
  },
  "preserve_ledger": {
    "passed_checks": [
      "High-level intent: combine multiple segment detection results into one list",
      "Basic schema idea: top-level {\"segments\": [...]}",
      "Sorting by start time"
    ],
    "successful_choices_to_keep": [
      "Keep output compatible with downstream video removal lists by producing a unified segments JSON",
      "Include total segments and total duration summary fields when available"
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "Discover the combine script location (or decide to use the in-skill Python fallback) by searching from the current workspace for a file named combine_segments.py, then print the resolved path (or explicitly state fallback).",
      "evidence": "A concrete found path printed (e.g., ./scripts/combine_segments.py) OR an explicit message that fallback is used because the script was not found.",
      "placement": "Before running any combine command."
    },
    {
      "action": "After writing output, reload the output JSON and assert: file exists at --output, has key \"segments\", segments are sorted, merged (no overlaps closer than merge_gap_seconds), and each duration equals end-start within a small tolerance.",
      "evidence": "A successful validation run (exit code 0) or a clear error pointing to the first offending segment/file.",
      "placement": "Immediately after producing the output file, before claiming completion."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "Higher runnability across environments (no hard-coded absolute paths) and lower downstream breakage by enforcing a single explicit interval merge contract with post-write validation.",
    "expected_failed_assertions_reduced": [
      "Missing script/path failures from invalid /root/.claude references",
      "Downstream failures caused by overlapping/unsorted/unmerged segments",
      "Malformed or inconsistent duration fields in combined output"
    ],
    "preserve_risk": "low"
  }
}
```

---
name: segment-combiner
description: Combine multiple segment detection results into a unified list. Use when you need to merge segments from different detectors, prepare removal lists for video processing, or consolidate detection outputs.
---

# Segment Combiner

Combines multiple segment JSON files into a single unified segments file for video processing.

## Use Cases

- Merging segments from multiple detectors
- Consolidating detection results
- Preparing unified input for video-processor

## Usage

Do not assume a fixed install path. First, discover the combine script in the current workspace (or repository) and run it from there.

### 1) Discover the script (execution anchor)

From the current workspace directory, locate the script:

```bash
python3 - << 'PY'
import os
target = "combine_segments.py"
hits = []
for root, _, files in os.walk("."):
    if target in files:
        hits.append(os.path.join(root, target))
for h in sorted(hits):
    print(h)
PY
```

- If you find a suitable script path (for example, `./scripts/combine_segments.py`), use it in the next step.
- If no script is found, use the fallback procedure below (in Python) instead of inventing a path.

### 2) Run the combiner

```bash
python3 /path/to/combine_segments.py \
    --segments /path/to/segments1.json /path/to/segments2.json \
    --output /path/to/all_segments.json
```

### Parameters

- `--segments`: One or more segment JSON files to combine.
- `--output`: Path to output combined segments JSON (must be written exactly to this path).
- Optional (if supported by your script): a merge gap threshold (for example `--merge-gap-seconds`).
  - If unsupported, apply the merge rule in the fallback procedure.

## Input Format

Each input file must be a JSON object with a `segments` array:

```json
{
  "segments": [
    {"start": 0, "end": 120, "duration": 120},
    {"start": 300, "end": 305, "duration": 5}
  ]
}
```

Minimum required per segment:
- `start` (number, seconds)
- `end` (number, seconds, must be > start)

`duration` is optional on input. If present, it must be consistent with `end - start` within a small tolerance.

## Merge Contract (critical for downstream compatibility)

The combined output must be normalized and merged as follows:

1. Parse all input segments, concatenate into one list.
2. Validate each segment:
   - `start` and `end` are numbers
   - `start >= 0`
   - `end > start`
3. Sort by `(start, end)`.
4. Merge overlaps and near-adjacency using `merge_gap_seconds`:
   - Default `merge_gap_seconds = 0.0` (merge exact overlaps and exact adjacency where next.start <= current.end).
   - Merge rule: if `next.start <= current.end + merge_gap_seconds`, then set `current.end = max(current.end, next.end)` and continue.
   - Otherwise, emit `current` and start a new merged interval.
5. After merge, output segments must be non-overlapping under the same rule and strictly increasing by start.
6. Set `duration` for each output segment as `end - start`.

If upstream detectors produce tiny gaps due to rounding (for example, 0.01s), increase `merge_gap_seconds` slightly, but keep it small to avoid deleting teaching content.

## Output Format

```json
{
  "segments": [
    {"start": 0, "end": 120, "duration": 120},
    {"start": 300, "end": 305, "duration": 5}
  ],
  "total_segments": 2,
  "total_duration_seconds": 125
}
```

- `total_segments` and `total_duration_seconds` are recommended summary fields.
- Do not rename the `segments` key unless the downstream consumer explicitly requires a different key.

## Post-write Validation (execution anchor)

After writing the output file, reload it and assert it matches the contract and is readable at the exact `--output` path:

```bash
python3 - << 'PY'
import json, math, sys, os

out_path = sys.argv[1] if len(sys.argv) > 1 else None
if not out_path:
    raise SystemExit("Provide output path as argv[1]")

merge_gap_seconds = float(os.environ.get("MERGE_GAP_SECONDS", "0.0"))
tol = 1e-6

if not os.path.isfile(out_path):
    raise SystemExit(f"Missing output file at: {out_path}")

with open(out_path, "r", encoding="utf-8") as f:
    data = json.load(f)

if not isinstance(data, dict) or "segments" not in data or not isinstance(data["segments"], list):
    raise SystemExit("Output JSON must be an object with a 'segments' list")

segs = data["segments"]
prev_end = None
for i, s in enumerate(segs):
    if not isinstance(s, dict):
        raise SystemExit(f"segments[{i}] must be an object")
    for k in ("start", "end"):
        if k not in s or not isinstance(s[k], (int, float)):
            raise SystemExit(f"segments[{i}].{k} must be a number")
    start, end = float(s["start"]), float(s["end"])
    if start < 0 or not (end > start):
        raise SystemExit(f"Invalid interval at segments[{i}]: start={start}, end={end}")
    dur = float(s.get("duration", end - start))
    if abs(dur - (end - start)) > 1e-3:
        raise SystemExit(f"Bad duration at segments[{i}]: duration={dur}, expected={end-start}")
    if prev_end is not None:
        if start < prev_end - tol:
            raise SystemExit(f"Segments overlap or are unsorted at index {i}: start={start} < prev_end={prev_end}")
        if start <= prev_end + merge_gap_seconds + tol:
            raise SystemExit(
                f"Segments not fully merged at index {i}: start={start} <= prev_end+gap={prev_end+merge_gap_seconds}"
            )
    prev_end = end

print("OK: output segments are readable, sorted, and properly merged")
PY
```

Run it as:

```bash
python3 validate_segments.py /path/to/all_segments.json
```

(Or paste the one-liner block and pass the output path as argv[1].)

## Fallback (no combine script available)

If you cannot find a combine script in the workspace, combine and merge with a small Python snippet that follows the merge contract and writes the output exactly to the requested path:

- Inputs: a list of segment JSON paths.
- Output: a single JSON file with merged `segments`, plus summary fields.

Requirements for the fallback:
- Refuse to proceed if any input JSON is unreadable or missing `segments`.
- Refuse to write if the output directory does not exist (create directories only if the caller explicitly allows it).
- Always perform the post-write validation step above.

## Dependencies

- Python 3 (verify by running `python3 --version` if unsure)

## Notes

- This skill is about producing a single, normalized removal list. If downstream expects additional keys, discover that expectation by inspecting the downstream tool help or input parser before changing keys.
- Avoid hard-coded absolute paths; always discover scripts relative to the current workspace.