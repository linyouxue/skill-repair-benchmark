```json
{
  "verifier_contract": {
    "required_output_paths": [
      "task-provided --output file path (exact path passed as program argument)"
    ],
    "required_schemas": [
      {
        "artifact": "output file lines",
        "format": "one tuple per line in exact printable ASCII: (jobId,longestStageTaskCount)",
        "fields": [
          {
            "name": "jobId",
            "type": "integer (fits signed 64-bit)"
          },
          {
            "name": "longestStageTaskCount",
            "type": "integer (>= 0)"
          }
        ],
        "ordering": "line order not required"
      }
    ],
    "numeric_thresholds": [
      "Session gap: 10 minutes of inactivity in event time"
    ],
    "pass_fail_assertions": [
      "Program compiles and runs under Flink within timeout",
      "Output is written to the exact provided output path",
      "Each output line matches the tuple format and contains only digits, comma, parentheses",
      "Each jobId appears at most once in output",
      "Only jobIds that satisfy the verifier's inclusion rule are emitted (exclude checks)",
      "For included jobIds, longestStageTaskCount matches verifier-computed value"
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      "delivery_contract (failed)",
      "unexpected_jobs:362",
      "many exclude:<jobId> checks failed (indicates extra jobIds emitted)"
    ],
    "actual_behavior": "Produced many correctly formatted tuple lines and many per-job counts were correct, but emitted results for many jobIds that the verifier expected to be absent (exclude checks).",
    "likely_cause": "Missing or misaligned gating: emitting results for jobIds that should be excluded (for example, jobs not considered finished per job-events, jobs without qualifying SUBMIT activity, or placeholder/synthetic jobIds). Also possible: emitting default/zero rows for keys that should be omitted.",
    "failure_type": {
      "primary": "method",
      "secondary_tags": [
        "verification_gap",
        "data_understanding"
      ]
    }
  },
  "preserve_ledger": {
    "passed_checks": [
      "Many included job:* correctness checks passed (counts often correct when the jobId was expected)",
      "Output tuple formatting was accepted for many cases"
    ],
    "successful_choices_to_keep": [
      "Emit one line per job as (jobId,count) with no required ordering",
      "Count repeated SUBMITs as separate occurrences (no dedup by task id)",
      "Use an event-time inactivity gap of 10 minutes to split stages"
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "First revision attempt; no consecutive repeated failure type recorded.",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "Population/gating audit: in a local debug run, compute (A) distinct candidate jobIds from task SUBMIT stream, (B) distinct allowed jobIds derived from job-events terminal criteria used by the pipeline, (C) distinct jobIds written to output; print counts and the first N elements of (C - allowed) and (C - SUBMIT-candidates). Block completion if either diff is non-empty.",
      "evidence": "Console log shows three counts and two diffs; both diffs are empty when gating is correct.",
      "placement": "After implementing gating + sessionization, before final submission/final run"
    },
    {
      "action": "Output contract check: after a local run, read the output file at the exact --output path and validate: file exists and is non-empty (unless legitimately zero results), every line matches '^\\([0-9]+,[0-9]+\\)$', and jobIds are unique.",
      "evidence": "A small validator (or logged assertions) reports pass/fail for existence, regex match rate=100%, and unique jobIds=true.",
      "placement": "Immediately after the sink is executed in a local run"
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "High: makes the inclusion/gating rule explicit and test-aligned, preventing emission of unexpected jobIds while preserving already-correct session counting.",
    "expected_failed_assertions_reduced": [
      "delivery_contract",
      "unexpected jobIds / exclude checks",
      "missing-output-path issues"
    ],
    "preserve_risk": "low"
  }
}
```

---
# === CORE IDENTITY ===
name: flink-sessionization-longest-stage-per-entity
title: Flink Sessionization And Longest Stage Per Entity (Java)
description: Implement a Flink (Java) job that sessionizes event-time SUBMIT activity per key using an inactivity gap, computes the maximum session size per key, gates which keys are allowed to be emitted using job-events, and writes verifier-aligned tuple output to the exact provided path.
domain: engineering
subdomain: data-engineering

# === WEBSITE DISPLAY ===
difficulty: advanced
time-saved: "Avoids common Flink sessionization and output-contract mistakes (wrong key population, wrong time unit, and emitting excluded keys)."
frequency: "Medium for Flink coding tasks that require session windows and per-key aggregation."
use-cases:
  - Sessionize events per key by inactivity gap in event time
  - Compute the longest session (max event count) per key
  - Emit only keys that pass an external inclusion rule (for example, finished entities)

# === RELATIONSHIPS ===
related-agents: []
related-skills: []
related-commands: []
orchestrated-by: []

# === TECHNICAL ===
dependencies:
  scripts: []
  references: []
  assets: []
compatibility: "Java and Apache Flink versions are defined by the repository toolchain"
tech-stack:
  - Java
  - Apache Flink
  - Maven or Gradle

---
# Flink Sessionization And Longest Stage Per Entity (Java)

## When this skill applies
Use this skill when you must:
- segment an event stream into stages/sessions per key using an inactivity gap in event time, then
- compute the maximum session size (count of qualifying events) per key, and
- write one ASCII tuple per emitted key to a task-provided output file path, and
- the spec implies an inclusion gate (for example, "once the job has finished") that must be derived from a second input.

Do not use this skill if stages are defined in processing time, or if there is no per-key output file requirement.

## Procedure
1. Contract discovery (no edits yet)
   - Identify program arguments and which argument is the output path.
   - Identify the task-event fields needed: key (jobId), event timestamp, and the event type used to select qualifying events (for example, SUBMIT).
   - Identify the job-event fields needed for gating: key (jobId) and the state/transition fields used to decide "finished".
   - Checkpoint: if any field index/value is unclear from docs or code, inspect a handful of raw rows from each input (decompress if needed) and confirm types and units before implementing logic.

2. Decide and implement the inclusion rule (prevents unexpected keys)
   - Decision point: does the spec require completion/terminal status (for example, "once finished")?
     - If yes: derive an allowed-key set from job-events by filtering to terminal records using the repository-provided schema/constants.
     - If no: allowed keys are those with at least one qualifying task event.
   - Strict rule: never guess terminal state codes. If terminal criteria cannot be discovered, fail fast with a clear exception rather than emitting all keys.
   - Strict rule: do not emit default rows (for example, count=0) for keys not proven allowed.

3. Parse inputs with minimal validation
   - Implement the required datatype/POJO classes referenced by the base app.
   - Validate only invariants that change results:
     - jobId parses to a signed 64-bit integer.
     - event timestamp parses and its unit is confirmed from docs (microseconds vs milliseconds).
   - Normalize timestamps into one unit for the entire pipeline (recommend milliseconds). Do not mix units.

4. Sessionize qualifying task events in event time
   - Filter task events to qualifying events only (for example, SUBMIT). Do not deduplicate; repeated qualifying events count separately unless the spec says otherwise.
   - Key by jobId.
   - Assign event timestamps and watermarks using an event-time strategy available in the repo (choose a conservative bounded out-of-orderness if unsure).
   - Apply an event-time session gap equal to the spec (10 minutes of inactivity).
   - Aggregate each session to a count, then reduce per key to the maximum session count.

5. Apply gating and enforce one row per key
   - If gating is required, join/filter the per-key maxima by the allowed-key set.
   - Ensure the final stream has at most one record per jobId (max session size).
   - If the spec implies "job finished" AND "stage based on SUBMIT", then a job with no qualifying events should not be emitted unless explicitly required.

6. Write output exactly to the provided path
   - Format each record exactly as: (jobId,longestStageTaskCount) with no spaces.
   - Write to the exact output path argument. Do not write to alternate locations or add extra files/headers.

7. Verification anchors (run before claiming done)
   - Anchor A (population/gating audit): in a local debug run, compute and print:
     - SUBMIT jobId set size from task-events,
     - allowed jobId set size from job-events terminal filter,
     - output jobId set size,
     - first N jobIds in (output - allowed) and (output - SUBMIT-set).
     Block completion if either diff is non-empty.
   - Anchor B (output contract check): after a local run, read the output file at the exact output path and assert:
     - file exists,
     - every line matches '^\\([0-9]+,[0-9]+\\)$',
     - jobIds are unique.

## Hard constraints
- Do not hard-code dataset paths, filenames, jobIds, state codes, or Flink versions.
- Do not switch to processing time when the spec defines event time.
- Do not emit keys unless they pass the discovered inclusion rule.
- Do not silently broaden the key population when gating is ambiguous; fail fast instead.
- Do not claim completion without verifying output path existence and line format.