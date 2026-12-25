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
    "numeric_thresholds": [],
    "pass_fail_assertions": [
      "Program compiles and runs under Flink within timeout",
      "Output is written to the exact provided output path",
      "Each jobId appears at most once in output",
      "Output contains no unexpected jobIds (negative/exclude checks pass)",
      "Per included jobId, longestStageTaskCount matches verifier-computed value"
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      "delivery_contract (failed)",
      "unexpected jobIds included: unexpected_jobs:362",
      "many exclude:<jobId> checks failed (indicates extra jobIds emitted)"
    ],
    "actual_behavior": "Job produced many correctly formatted tuple lines, but emitted results for many jobIds that the verifier expected to be absent (exclude checks), causing delivery_contract failure.",
    "likely_cause": "Missing or incorrect key inclusion rule: results were emitted for jobIds that should not be reported (e.g., jobs not considered 'finished' by job-events terminal criteria used by the verifier, jobs outside a required job-events-derived population, or synthetic/placeholder ids). A second contributor can be emitting default/zero rows for keys that should be omitted.",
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
      "Most job:* correctness checks passed (many included jobIds had correct counts)",
      "Output line shape (parenthesized pair) was accepted by the verifier for many cases"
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
      "action": "Before finalizing, derive the output jobId population from job-events using documented terminal state(s), then compare it to the produced output jobId set (set equality or subset rule per decision).",
      "evidence": "Two counts and a diff: (1) number of distinct finished jobIds from job-events, (2) number of distinct jobIds in output, and a list of jobIds present only in output. If any output-only jobId exists, block completion and fix the gating/filtering logic.",
      "placement": "After pipeline implementation, before writing/declaring completion"
    },
    {
      "action": "After writing the output file, reload it and validate format and uniqueness.",
      "evidence": "File exists at the exact provided output path; every line matches '^\\([0-9]+,[0-9]+\\)$'; jobId is unique across lines.",
      "placement": "Immediately after the sink/write step in the job, as a local post-run validation when running locally"
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "High: makes the inclusion/gating rule explicit and verifier-aligned, preventing emission of unexpected jobIds that fail delivery/exclude checks, while preserving the already-correct session counting logic.",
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
description: Implement a Flink (Java) job that sessionizes event-time SUBMIT activity per key using an inactivity gap, computes the maximum session size per key, gates which keys are allowed to be emitted, and writes verifier-aligned tuple output to the exact provided path.
domain: engineering
subdomain: data-engineering

# === WEBSITE DISPLAY ===
difficulty: advanced
time-saved: "Avoids common Flink sessionization and output-contract mistakes (wrong key population, wrong time unit, and missing post-run validation)."
frequency: "Medium for Flink coding tasks that require session windows and per-key aggregation."
use-cases:
  - Sessionize events per user/job/device by inactivity gap in event time
  - Compute longest session or largest burst (max count) per key
  - Produce grader-aligned file outputs for offline evaluation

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
compatibility: "Java (version per repo toolchain); Apache Flink (version per repo)"
tech-stack:
  - Java
  - Apache Flink
  - Maven or Gradle

---
# Flink Sessionization And Longest Stage Per Entity (Java)

## When this skill applies
Use when the task asks you to:
- form sessions/stages per key from an event stream using an inactivity gap in event time, and
- compute the maximum session size (count of events) per key, and
- write one tuple per key to a task-provided local output file.

Do NOT use if:
- the task defines stages using processing time (not event time), or
- output is not a local file sink.

## Procedure (reusable workflow)

1. Discover the contract (no irreversible edits)
   - Identify: input arguments (task input, job input, output path), and how output is written in the provided skeleton/base class.
   - Read the provided schema docs to confirm:
     - event-time column and its unit (micro/milli/seconds),
     - key column (e.g., jobId),
     - task event type column and the value meaning SUBMIT,
     - job terminal state column and the value(s) meaning finished/terminated.
   - Checkpoint: if any of these are unclear, inspect a few raw lines from each input and confirm the indexes/types before coding.

2. Define the key inclusion rule (prevents unexpected jobIds)
   - Decision point: is the task phrased as "once the job has finished" or does it otherwise imply gating?
     - If yes: only emit keys that have a terminal "finished" (or equivalent) record in the job-events input.
     - If no: emit keys based solely on qualifying task events.
   - Implement gating from observed job-events data (not assumptions):
     - Build a distinct set/stream of allowed keys from job-events using the discovered terminal state values.
     - If the terminal state values cannot be determined from docs or code, fail fast with a clear exception (do not guess and do not emit all keys).

3. Parse inputs with minimal validation
   - Implement required POJO/datatype classes for task-events and job-events used by the pipeline.
   - Validate parsing invariants that affect correctness:
     - required numeric fields parse successfully (jobId, timestamp),
     - required categorical fields exist (event type / state).
   - Constraint: convert event-time into one chosen unit for the entire job (for Flink event time, milliseconds is typical). Never mix microseconds and milliseconds.

4. Build sessionization per key (event time)
   - Filter task events to only those that define stage membership (e.g., SUBMIT).
   - Key by the entity id.
   - Assign event timestamps and watermarks in event time using APIs available in the repo.
     - If watermark API choice is unclear, prefer a bounded-out-of-orderness strategy and keep it conservative.
   - Sessionize using an inactivity gap equal to the task definition (e.g., 10 minutes).
   - Aggregate each session to its event count (do not deduplicate unless explicitly required).
   - Reduce per key to the maximum session count.

5. Apply gating and enforce one output row per key
   - If a gating rule was selected in step 2, filter results to allowed keys before output.
   - Constraint: do not output default rows for keys that are not in the allowed-key set.
   - Constraint: ensure the final result has at most one record per key (max session size).

6. Write output exactly to the provided path
   - Format each result line exactly as: (jobId,longestStageTaskCount) with no spaces.
   - Write to the exact output path argument.
   - Constraint: do not change output location, add extra headers, or write additional side files.

7. Verification anchors (must run before declaring done)
   - Anchor A (compile): discover the build tool by checking for build files (pom.xml/build.gradle) and run a compile/test command supported by the repo.
     - Expected evidence: successful exit code; no compilation errors.
     - Fallback: if tests are too slow, run the minimal compile target only.
   - Anchor B (population/gating): derive allowed jobIds from job-events (using the same terminal-state filter as the pipeline) and compare to output jobIds.
     - Expected evidence: no output-only jobIds; if gating implies exact coverage, counts match; otherwise, output is a subset explained by the task rule (e.g., requires at least one SUBMIT).
   - Anchor C (output schema/path): after a local run, reload the output file at the exact requested path and validate:
     - every line matches '^\\([0-9]+,[0-9]+\\)$'
     - each jobId appears at most once

## Hard constraints (avoid brittle/unsafe behavior)
- Do not hard-code dataset paths, filenames, numeric ids, or Flink versions.
- Do not emit results for keys outside the explicitly implemented inclusion rule.
- Do not assume timestamp units; verify from docs and enforce a single conversion.
- Do not switch to processing time when the spec is event time.
- Do not claim completion without verifying the output file exists at the provided path and passes format + uniqueness checks.