json
{
  "verifier_contract": {
    "required_output_paths": [
      "pauses.json (path provided by caller via --output)"
    ],
    "required_schemas": [
      {
        "artifact": "pauses.json",
        "schema": {
          "type": "object",
          "required": [
            "method",
            "segments",
            "total_segments",
            "total_duration_seconds",
            "parameters"
          ],
          "properties": {
            "method": {
              "type": "string"
            },
            "segments": {
              "type": "array",
              "items": {
                "type": "object",
                "required": [
                  "start",
                  "end",
                  "duration"
                ],
                "properties": {
                  "start": {
                    "type": "number"
                  },
                  "end": {
                    "type": "number"
                  },
                  "duration": {
                    "type": "number"
                  }
                }
              }
            },
            "total_segments": {
              "type": "integer"
            },
            "total_duration_seconds": {
              "type": "number"
            },
            "parameters": {
              "type": "object"
            }
          }
        }
      }
    ],
    "numeric_thresholds": [
      "min_duration default is 2.0 seconds for long-pause removal",
      "threshold_ratio must be within [0.05, 0.95]",
      "window_size_seconds must be >= 5.0",
      "segment_duration_tolerance_seconds default 0.02"
    ],
    "pass_fail_assertions": [
      "pauses.json exists at the exact caller-specified --output path and is readable",
      "Output JSON is parseable and contains required keys with correct types",
      "Segments are sorted by start, non-overlapping, and each satisfies end > start",
      "Each segment duration is consistent with end-start within tolerance",
      "If media duration is provided to the validator, all segments lie within [0, media_duration]",
      "total_segments equals len(segments) and total_duration_seconds equals sum(durations) within tolerance"
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      {
        "check": "Environment/tool alignment (no hardcoded skill paths)",
        "evidence": "Hardcoded /root/.claude/skills path did not exist in the environment.",
        "impact": "Commands failed before any detection could run.",
        "likely_cause": "Assumed fixed filesystem layout instead of discovering script location.",
        "failure_type": {
          "primary": "environment",
          "secondary_tags": [
            "environment_mismatch"
          ]
        }
      },
      {
        "check": "Executor compatibility (single-command rule)",
        "evidence": "Executor rejected running multiple commands in one tool call unless chained.",
        "impact": "Reruns, wasted time, increased chance of partial outputs.",
        "likely_cause": "Skill presented multi-command sequences without a chaining rule.",
        "failure_type": {
          "primary": "method",
          "secondary_tags": [
            "constraint_violation"
          ]
        }
      },
      {
        "check": "Deterministic, cut-ready timestamps (timebase must be known)",
        "evidence": "Skill allowed proceeding with unknown time step and described timestamps as approximate.",
        "impact": "Downstream cutting and reporting can be inconsistent or wrong.",
        "likely_cause": "Missing strict precondition on energies timebase mapping.",
        "failure_type": {
          "primary": "method",
          "secondary_tags": [
            "verification_gap",
            "wrong_abstraction_level"
          ]
        }
      },
      {
        "check": "Bounded fallback and avoidance of ad-hoc tool switching",
        "evidence": "Detection misses led to manual sweeps and switching to other tools.",
        "impact": "Unstable behavior across videos and hard-to-verify outputs.",
        "likely_cause": "Fallback policy was permissive and under-specified.",
        "failure_type": {
          "primary": "method",
          "secondary_tags": [
            "overfit_or_hardcode"
          ]
        }
      }
    ],
    "actual_behavior": "The skill hardcoded non-existent paths, suggested multi-command execution patterns the environment rejected, allowed emitting approximate timestamps when the energies timebase was unknown, and permitted broad method switching rather than a single bounded calibration fallback with strict validation gates.",
    "likely_cause": "Environment mismatch (filesystem and executor constraints) plus method-level gaps: missing hard preconditions for timebase and missing deterministic, bounded fallback with mandatory re-validation.",
    "failure_type": {
      "primary": "environment",
      "secondary_tags": [
        "environment_mismatch",
        "verification_gap",
        "overfit_or_hardcode"
      ]
    }
  },
  "preserve_ledger": {
    "passed_checks": [
      "Structured JSON output with segments and summary fields",
      "Local dynamic threshold approach can adapt to varying speaker volume",
      "Supports start-time skipping as an input control"
    ],
    "successful_choices_to_keep": [
      "Keep min_duration default at 2 seconds for long pauses",
      "Keep sliding-window local baseline approach as the primary detection mode",
      "Keep output fields: method, segments, total_segments, total_duration_seconds, parameters"
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "First revision attempt in this episode.",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "Discover the detect_pauses.py script location (do not assume a fixed install path) and run it in a single chained command that also validates the produced pauses.json at the exact caller-provided --output path.",
      "evidence": "The command prints the resolved script path, exits non-zero on failure, and prints 'ok' with segment count and total duration when validation passes; pauses.json exists and is readable at the requested path.",
      "placement": "Immediately before and after the first detector run."
    },
    {
      "action": "If coverage is implausible (zero segments or total_duration_seconds < min_duration), run a bounded sweep over threshold_ratio (and at most one alternate window_size_seconds) and re-run the same validator after each attempt; stop at the first setting that passes gates.",
      "evidence": "A small printed table of tried parameters with resulting segment count and total duration; the chosen parameters appear in pauses.json parameters; validation passes for the chosen run.",
      "placement": "After the first validation checkpoint when the plausibility gate fails."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "More reliable execution in varied environments by removing hardcoded paths, enforcing a single-command rule compatible with the executor, requiring a known timebase for cut-ready timestamps, and using a deterministic bounded calibration fallback with mandatory schema/segment validation.",
    "expected_failed_assertions_reduced": [
      "Script-not-found due to hardcoded /root/.claude paths",
      "Executor rejections for multi-command calls",
      "Downstream cutting/report mismatches due to unknown timebase",
      "Invalid/overlapping/out-of-range segments slipping through"
    ],
    "preserve_risk": "low"
  },
  "principles_selected": [
    {
      "name": "fallback-after-tool-failure",
      "applies_because": "Initial detection can legitimately yield empty/implausible results; prior behavior drifted into ad-hoc sweeps and unrelated tool switching.",
      "addresses_evidence": "Opening/pauses missed and later manual sweeps/tool switches.",
      "induces_operation": "Add one bounded parameter sweep with re-validation after each attempt and a hard stop on failure.",
      "preserve_constraint": "Keeps the local dynamic threshold method as primary and keeps min_duration default."
    },
    {
      "name": "transfer-preserving-repair",
      "applies_because": "Hardcoded paths and instance-specific execution guidance reduced reuse and caused environment mismatch.",
      "addresses_evidence": "Non-existent /root/.claude path; multi-command execution pattern mismatch.",
      "induces_operation": "Replace fixed paths with discovery; add a reusable single-command chaining rule; remove instance-specific caveats like 'approximate timestamps'.",
      "preserve_constraint": "Preserves the existing output schema and detection approach."
    },
    {
      "name": "input-schema-validation",
      "applies_because": "Verifier-sensitive failures include malformed segments and downstream arithmetic inconsistency; early schema/segment validation prevents propagating bad segments.",
      "addresses_evidence": "Strict rejection risk from segment/math inconsistencies and missing validation gates.",
      "induces_operation": "Mandatory post-write validator that checks schema, sorting, non-overlap, and duration math (including totals).",
      "preserve_constraint": "Retains the same JSON keys and segment conventions while enforcing correctness."
    }
  ]
}
```

```markdown
---
name: pause-detector
description: Detect pauses and silence in audio by comparing short-time energy to a local baseline, with bounded auto-calibration and strict segment validation for downstream cutting/reporting.
---

# Pause Detector

Detects pauses and low-energy segments using a local dynamic threshold over windowed energy measurements. Produces cut-ready time segments in seconds and fails fast if inputs or outputs are not consistent.

## Use Cases

- Detecting long pauses in lectures
- Finding low-audio breaks between sections
- Producing removal segments for a downstream "remove pauses/opening" pipeline

## Usage

Do not assume a fixed install path for this skill. Locate the script first (repo-relative or workspace search), then run it.

Example (single tool call; chain with && so it is one command):

```bash
SCRIPT_PATH="$(python3 -c "import os; cands=[]; 
import glob; 
cands+=glob.glob('**/scripts/detect_pauses.py', recursive=True);
print(cands[0] if cands else '', end='')")" && \
test -n "$SCRIPT_PATH" && \
python3 "$SCRIPT_PATH" --energies /path/to/energies.json --output /path/to/pauses.json
```

## Inputs and Assumptions (must verify before relying on results)

Before running, verify:

- The energies JSON exists and is readable.
- Energies correspond to uniform, consecutive time windows over the full audio timeline.
- The file provides an explicit timebase (for example, a top-level field like window_seconds, hop_seconds, frame_seconds, or equivalent).

Strict rule: do not emit cut-ready timestamps if the timebase is unknown. If the energies file does not include a usable time step, stop and require the upstream energy step to write it.

Also verify:

- Energies are non-negative.
- Energies are not all identical (flat signals break local baselines).

## Parameters

- --energies: Path to energy JSON file
- --output: Path to output JSON file
- --start-time: Start analyzing from this second (default: 0). Use only when you have evidence of a non-teaching lead-in.
- --threshold-ratio: In (0, 1). A window is pause-like when:
  energy[t] < local_baseline[t] * threshold_ratio
  Lower values remove more; higher values remove less.
- --min-duration: Minimum pause duration in seconds (default: 2.0).
- --window-size: Local baseline window size in seconds (default: 30.0).

Strict constraints:

- threshold_ratio must be within [0.05, 0.95].
- window_size must be >= 5.0 seconds.
- Keep min_duration at 2.0 seconds unless the caller explicitly requires otherwise.
- Do not run unbounded manual sweeps. Use the bounded calibration workflow below.

## Output Format

Output is written to the exact path provided by --output and must be readable at that path.

```json
{
  "method": "local_dynamic_threshold",
  "segments": [
    {"start": 610.0, "end": 613.0, "duration": 3.0}
  ],
  "total_segments": 1,
  "total_duration_seconds": 3.0,
  "parameters": {
    "threshold_ratio": 0.5,
    "window_size": 30.0,
    "min_duration": 2.0,
    "start_time": 0.0
  }
}
```

Segment convention:

- start and end are seconds from the start of the media.
- Segments are half-open: [start, end).
- Segments must be sorted by start time and non-overlapping.
- duration is end - start.

## Workflow (with checkpoints and decision points)

Executor rule: if your environment runs commands one-at-a-time, always chain sub-steps into a single shell command using && (or ; if you intentionally allow continuation). Do not provide multi-command sequences as separate executor calls.

1. Input validation checkpoint (must pass before detection)

- Confirm energies file exists and is parseable JSON.
- Confirm a timebase field exists (window/hop seconds). If missing: stop and do not proceed.
- Confirm basic sanity (non-negative, not all identical).

2. Run detection with baseline parameters

- Start with defaults unless there is concrete evidence they are unsuitable.

3. Mandatory output validation checkpoint (do not proceed without passing)

Validate the produced pauses.json at the exact --output path:

- File exists and is readable.
- JSON parse succeeds.
- Required keys exist and have correct types.
- segments are sorted by start time, non-overlapping, and each has end > start.
- For each segment, abs((end - start) - duration) <= 0.02 seconds.
- total_segments equals len(segments).
- total_duration_seconds equals sum(segment durations) within 0.02 seconds.

Example validator (single command; adjust output path):

```bash
python3 -c "import json,sys,math; p=sys.argv[1]; d=json.load(open(p)); 
req=['method','segments','total_segments','total_duration_seconds','parameters']; 
assert all(k in d for k in req); 
seg=d['segments']; assert isinstance(seg,list); 
tol=0.02; 
for s in seg: 
  assert float(s['end'])>float(s['start']); 
  assert abs((float(s['end'])-float(s['start']))-float(s['duration']))<=tol; 
for i in range(len(seg)-1): 
  assert float(seg[i]['start'])<=float(seg[i+1]['start']); 
  assert float(seg[i]['end'])<=float(seg[i+1]['start']); 
assert int(d['total_segments'])==len(seg); 
sd=sum(float(s['duration']) for s in seg); 
assert abs(float(d['total_duration_seconds'])-sd)<=tol; 
print('ok', len(seg), round(sd,3))" /path/to/pauses.json
```

4. Coverage plausibility gate (decision point)

If any of these are true, treat the result as unusable and do not proceed downstream:

- total_segments == 0
- total_duration_seconds < min_duration

Then run bounded auto-calibration (Step 5). Otherwise, finish.

5. Bounded auto-calibration fallback (deterministic; short; re-validate each try)

Try threshold_ratio values from conservative to more aggressive, stopping at the first setting that passes validation AND the plausibility gate:

- Candidate threshold_ratio values: 0.6, 0.5, 0.4, 0.35, 0.3

Keep window_size fixed for the first sweep.

If all fail the plausibility gate, try exactly one alternate window_size (for example, 60.0 seconds) and repeat the same threshold_ratio sweep once.

After each attempt:

- Write pauses.json to the same --output path (overwrite is allowed).
- Re-run the mandatory output validation checkpoint.
- Apply the plausibility gate.

If all bounded attempts fail, stop and return failure to the caller. Do not switch to unrelated tools unless the caller explicitly requests an alternate method and also requires emitting the same schema and conventions.

## Notes

- This skill only outputs candidate removal segments. A downstream cutter should merge/clip carefully and should measure final media durations from produced artifacts rather than assuming perfect arithmetic after encoding.
- Use --start-time only with evidence; otherwise it can hide failure to detect an opening.