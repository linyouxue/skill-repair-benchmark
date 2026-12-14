```json
{
  "verifier_contract": {
    "required_output_paths": [
      "./compressed_video.mp4",
      "./compression_report.json"
    ],
    "required_schemas": [
      {
        "name": "compression_report",
        "type": "object",
        "required_keys": [
          "original_duration_seconds",
          "compressed_duration_seconds",
          "removed_duration_seconds",
          "compression_percentage",
          "segments_removed"
        ],
        "segments_removed_item_schema": {
          "type": "object",
          "required_keys": [
            "start",
            "end",
            "duration"
          ],
          "types": {
            "start": "number",
            "end": "number",
            "duration": "number"
          },
          "constraints": [
            "start >= 0",
            "end > start",
            "abs(duration - (end-start)) <= 1e-3"
          ]
        },
        "constraints": [
          "segments_removed is an array",
          "segments_removed sorted by start",
          "segments_removed non-overlapping (next.start >= prev.end within small tolerance)",
          "original_duration_seconds ~= compressed_duration_seconds + removed_duration_seconds (tolerance <= 0.5s)",
          "compression_percentage ~= (removed_duration_seconds/original_duration_seconds)*100 (handle original=0)"
        ]
      }
    ],
    "numeric_thresholds": [
      "silence_min_duration_seconds: default 2.0 (long pauses)",
      "opening_trim_max_seconds: default 60.0 (remove only if clearly non-teaching)",
      "merge_gap_seconds: default 0.1 (merge tiny gaps from detector smoothing/rounding)",
      "math_tolerance_seconds: 0.5"
    ],
    "pass_fail_assertions": [
      "Input video exists and is readable: data/input_video.mp4",
      "Outputs exist and are readable at exactly ./compressed_video.mp4 and ./compression_report.json",
      "Report JSON matches schema and math consistency checks pass",
      "Removed segments are within original duration and do not overlap",
      "Processing avoids unsafe deletions: does not remove uncertain content; favors keeping teaching content"
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      "Skill was the wrong abstraction (segment combiner) and did not define how to produce required MP4 + report",
      "Hard-coded/incorrect path reporting (reported /root/... instead of workspace-relative outputs)",
      "Tool runner incompatibility: multi-command chaining caused execution failures",
      "ffmpeg concat filtergraph error due to wrong input ordering for concat (audio/video pad mismatch)"
    ],
    "actual_behavior": "Procedure focused on merging segment JSONs and suggested patterns that led to invalid command execution and incorrect ffmpeg filtergraphs; final output paths were inconsistently referenced versus workspace requirements.",
    "likely_cause": "Wrong task-family skill plus missing environment grounding on required output paths, missing schema validation for the report, and missing tool-compatible execution constraints; insufficiently specified ffmpeg concat construction.",
    "failure_type": {
      "primary": "method",
      "secondary_tags": [
        "environment",
        "path",
        "schema",
        "verification_gap",
        "overfit_or_hardcode"
      ]
    }
  },
  "preserve_ledger": {
    "passed_checks": [
      "Use discovery rather than hard-coded absolute paths",
      "Post-write validation concept (reload outputs and assert contract)",
      "Sort and merge interval lists to avoid overlaps"
    ],
    "successful_choices_to_keep": [
      "Prefer a Python fallback when a repository script is missing",
      "Keep merge gap small to avoid over-removing content",
      "Require final existence/readability checks at the exact output paths"
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "First revision attempt for this episode; no consecutive repeats recorded.",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "Run a discovery probe that prints: input path existence, ffmpeg availability/version, and video duration via ffprobe (or a Python fallback).",
      "evidence": "Console shows: input exists=true; ffmpeg path/version; a numeric original duration in seconds.",
      "placement": "At the start, before any detection or editing."
    },
    {
      "action": "After generating the cut list, run a validator that reloads segments_removed, asserts sorted/non-overlap/within-duration, and prints total removed seconds.",
      "evidence": "Validator prints OK and the computed removed_duration_seconds; or fails with the first offending segment index and reason.",
      "placement": "After detection+merge, before rendering the compressed video."
    },
    {
      "action": "After rendering, verify both artifacts at exact paths (./compressed_video.mp4 and ./compression_report.json), then re-probe compressed duration and validate report math consistency.",
      "evidence": "File exists checks succeed; ffprobe returns compressed duration; JSON validation prints OK including math equality within tolerance.",
      "placement": "Final step before claiming completion."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "Aligns the skill to the end-to-end video silence removal task, avoids brittle paths and multi-command chaining, uses environment discovery, constructs ffmpeg concat correctly, and enforces strict final output and JSON schema/maths validation at verifier-visible workspace paths.",
    "expected_failed_assertions_reduced": [
      "Missing or misplaced outputs due to path mismatch",
      "Malformed compression_report.json structure or inconsistent math",
      "Tool runner failures from chained shell commands",
      "ffmpeg concat filtergraph pad mismatch errors",
      "Overlapping or out-of-range removed segments that break downstream editing"
    ],
    "preserve_risk": "low"
  }
}
```

---
name: video-silence-remover
description: Remove non-teaching opening and long pauses from a video, producing a compressed MP4 and a JSON report with removed segments and consistent math.
---

# Video Silence Remover

Produce a new video with unnecessary opening and long pauses removed while preserving teaching content, plus a JSON report of removed segments.

## Inputs and outputs (do not change)

- Input video: data/input_video.mp4
- Output video: ./compressed_video.mp4
- Output report: ./compression_report.json

Write outputs exactly to those paths in the current workspace. Do not report alternative absolute paths.

## Workflow

### 0) Preconditions and environment discovery (execution anchor)

1. Confirm input exists and is readable:
   - data/input_video.mp4 must exist as a file.
2. Discover available tools (do not assume fixed locations):
   - Prefer ffmpeg + ffprobe if available.
   - If ffprobe is missing, fall back to parsing duration with a small Python library only if it is already installed; otherwise stop and request tool availability.
3. Measure original duration (seconds) using ffprobe when possible and record it for the report.

Execution anchor (single command, no chaining):
- Run a probe that prints tool availability and duration:
  - Evidence: prints ffmpeg version (or "missing"), and a numeric original duration.

### 1) Detect candidate removable segments

Goal: create a list of [start,end] segments to remove, including:
- Opening that is clearly non-teaching (often static/noise) at the beginning.
- Long pauses, typically silence longer than 2 seconds.

Constraints:
- Favor false negatives over false positives (keep teaching content).
- Do not remove uncertain segments; only remove segments that are confidently non-teaching or silent.

Parameters (tunable, keep defaults unless evidence says otherwise):
- silence_min_duration_seconds = 2.0
- merge_gap_seconds = 0.1 (to bridge tiny gaps from smoothing/rounding)
- opening_trim_max_seconds = 60.0 (never remove more than this as "opening" unless explicitly required)

Detection approach (choose the best available route):

A) Preferred: ffmpeg silencedetect
1. Run ffmpeg with the silencedetect filter to log silence start/end events.
2. Parse the log into silent intervals.
3. Keep intervals with duration >= silence_min_duration_seconds.

B) If a repository detector exists (optional)
1. Search in the workspace for a detector script (for example detect_silence.py or similar) rather than assuming a path.
2. Inspect its --help to discover required args and its timestamp semantics (windowing/smoothing can shift boundaries).
3. Run it only if you can confirm its output uses seconds from video start and produces monotonic timestamps.

Fallback handling:
- If detection output is ambiguous (missing end times, negative times, or timestamps beyond duration), discard those segments and proceed with the remaining valid ones.
- If no detection tool works, stop before rendering and report the missing dependency; do not guess segments.

### 2) Normalize and merge removed segments (decision point)

Normalize all candidate segments into one list, then merge to a non-overlapping removal plan.

Rules:
1. Clip to [0, original_duration_seconds].
2. Drop invalid segments (end <= start).
3. Sort by (start,end).
4. Merge overlaps and near-adjacency using merge_gap_seconds:
   - If next.start <= current.end + merge_gap_seconds, merge by current.end = max(current.end, next.end).
5. After merge, enforce strict non-overlap: next.start >= prev.end (within a small tolerance).
6. Compute duration for each segment as end - start.

Opening removal rule (bounded):
- Only remove an opening segment if it starts at 0 and is supported by evidence (for example, an initial long silence/static period). Do not create an opening segment longer than opening_trim_max_seconds without explicit requirement.

Execution anchor:
- Validate the merged segments list before video rendering:
  - Evidence: validator prints OK and total removed seconds.

### 3) Render compressed video (ffmpeg concat, tool-safe)

Create the kept segments (the complement of removed segments) and concatenate them.

Constraints:
- Prefer a filtergraph script file to avoid quoting/length issues.
- Avoid multi-command shell chaining; run one command per step.
- Preserve A/V sync; ensure video and audio are concatenated in the correct order.

Procedure:
1. Build keep segments from [0,original] minus removed segments.
2. Create an ffmpeg filter_complex graph that:
   - Trims each keep segment for video and audio.
   - Resets timestamps for each segment.
   - Concatenates with correct interleaving: [v0][a0][v1][a1]... concat=n=K:v=1:a=1 [v][a]
3. Run ffmpeg to produce ./compressed_video.mp4.
   - Choose stream mapping from [v] and [a].
   - If the input has no audio stream, render video-only and set concat to a=0 (decision based on ffprobe stream discovery).

Fallback handling for ffmpeg errors:
- If you get a media type mismatch or concat pad errors, re-check that concat inputs are interleaved [v][a] pairs and that n matches the number of keep segments.
- If audio is missing, do not include audio trim/concat pads.

### 4) Write compression_report.json and validate (execution anchor)

Write ./compression_report.json with exactly these keys:
- original_duration_seconds
- compressed_duration_seconds
- removed_duration_seconds
- compression_percentage
- segments_removed: array of {start,end,duration}

Compute:
- removed_duration_seconds = sum(segment durations)
- compressed_duration_seconds = measured duration of ./compressed_video.mp4 (ffprobe preferred)
- compression_percentage = (removed_duration_seconds / original_duration_seconds) * 100 (if original > 0 else 0)

Validation checks (must pass before completion):
- Both output files exist and are readable at:
  - ./compressed_video.mp4
  - ./compression_report.json
- JSON schema:
  - required keys exist
  - segments_removed is a list of objects with numeric start/end/duration
  - segments sorted and non-overlapping
  - each duration matches end-start within 1e-3
- Math consistency:
  - abs(original_duration_seconds - (compressed_duration_seconds + removed_duration_seconds)) <= 0.5 seconds
  - compression_percentage matches formula within small tolerance

If validation fails:
- Do not overwrite outputs repeatedly without fixing the cause.
- Fix the smallest root issue (segment bounds, merging, duration measurement) and re-run only the necessary step(s).

## Safety and non-brittle constraints

- Do not hard-code absolute paths or assume a fixed repository layout; discover scripts/tools from the current workspace.
- Do not remove content based on tiny pauses; use silence_min_duration_seconds >= 2.0 unless explicitly required otherwise.
- Keep merge_gap_seconds small (<= 0.25 by default) to avoid deleting short spoken transitions.
- Never claim success without verifying final artifacts at the exact required output paths.