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
      "Output contains exactly the expected set of jobIds (no missing, no unexpected)",
      "Per jobId, longestStageTaskCount matches verifier-computed value"
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      "delivery_contract (failed)",
      "unexpected_jobs present (delivery issue: unexpected_jobs:362)",
      "some include/exclude job checks failed (indicates output set mismatch)"
    ],
    "actual_behavior": "Produced an output file with many tuples, but included jobIds the verifier did not expect and/or missed some expected ones; line format appeared tuple-like but delivery contract failed due to job set mismatch.",
    "likely_cause": "Job selection/filtering logic not aligned with contract (e.g., emitting for jobs with no qualifying completion, or emitting for jobs absent from job events, or failing to restrict to jobs that finished). Also possible stage logic keyed incorrectly or not bounded to finished jobs, leading to extra emissions.",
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
      "Many per-job tests passed (most job:* checks in feedback were passed)",
      "Output tuple textual shape (parenthesized pair) was accepted for many cases"
    ],
    "successful_choices_to_keep": [
      "Emit one line per job as (jobId,count) with no required ordering",
      "Count repeated SUBMITs as separate occurrences (no dedup by task id)",
      "Use event-time inactivity gap of 10 minutes to split stages"
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "First revision attempt; no consecutive repeated failure type recorded.",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "After implementing logic, run the project test/build tool available in the repo (discover whether mvn/gradle is used) to compile and run at least the unit/integration tests or a local job run; then open the produced output file path passed to the job and validate line format and that jobId set is consistent with the chosen finished-job gating rule.",
      "evidence": "Successful build/test exit code; output file exists at the exact requested path; spot-check by parsing every line as the regex '^\\([0-9]+,[0-9]+\\)$' and verifying no duplicate jobId lines; if gating to finished jobs, count of distinct jobIds equals number of finished jobs discovered from job events for that input.",
      "placement": "End of procedure, before declaring completion"
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "High: converts a broad, non-executable skill into a Flink job implementation workflow with explicit gating and post-write validation to prevent unexpected/missing job outputs.",
    "expected_failed_assertions_reduced": [
      "delivery_contract",
      "unexpected_jobs",
      "output schema/format mismatches",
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
description: Implement and validate a Flink (Java) batch/stream job that sessionizes event-time activity per key using an inactivity gap, computes the maximum session size per key, and writes verifier-aligned tuple output to an exact path.
domain: engineering
subdomain: data-engineering

# === WEBSITE DISPLAY ===
difficulty: advanced
time-saved: "Avoids common Flink sessionization and output-contract mistakes (gating, watermarks, and post-write validation)."
frequency: "Medium for Flink coding tasks that require session windows and per-key aggregation."
use-cases:
  - Sessionize events per user/job/device by inactivity gap in event time
  - Compute longest session or largest burst (max count) per key
  - Produce verifier-aligned file outputs for offline grading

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
compatibility: "Java (version per repo toolchain); Apache Flink (version per repo); linux/macos/windows"
tech-stack:
  - Java
  - Apache Flink
  - Maven or Gradle

---
# Flink Sessionization And Longest Stage Per Entity (Java)

## When this skill applies
Use when the task asks you to:
- identify "stages/sessions/bursts" of events per key using an inactivity gap in event time, and
- compute the maximum session size (usually count of events) per key, and
- write results as tuples to a task-specified local output file.

Do NOT use if:
- the task requires joins across multiple event types without a clear per-key session boundary, or
- output is required to be a database sink / Kafka sink rather than a local file.

## Procedure (reusable workflow)

1. Discovery and contract pin-down (no code changes yet)
   - Locate the job entry class and any provided base classes/utilities.
   - Inspect how input arguments are parsed (names, required args, and output path handling).
   - Open the dataset schema docs included in the repo and identify:
     - the event-time field name and its unit (seconds/millis/micros),
     - the key field (e.g., jobId),
     - the activity/event type field and the literal/value(s) that represent "SUBMIT",
     - the job lifecycle field(s) and the literal/value(s) that represent "finished" (if required).
   - Checkpoint: write down (in comments or notes) the exact fields you will parse and the filters you will apply. If any are ambiguous, add a small discovery snippet (print a few parsed rows) rather than guessing.

2. Define strict gating rules (prevents unexpected outputs)
   - Decide whether results should be emitted for:
     a) only keys that have a "finished" record in the job events input, OR
     b) all keys that appear in task SUBMIT events.
   - Default rule for graded tasks that mention "once the job has finished": gate outputs to keys that are observed as finished in job events.
   - Implement gating as data, not as assumptions:
     - Build a set/stream of finished keys from job events using the documented terminal state(s).
     - If job events are missing/empty or the finished state is not found in docs, fail fast with a clear exception rather than silently emitting for all keys.

3. Parse inputs with schema validation
   - Implement the required datatype classes (POJOs) exactly as needed for parsing and downstream operations.
   - Validate parsing assumptions early:
     - Assert required columns exist (by index or header, depending on reader).
     - Reject lines that cannot be parsed into required numeric fields (log+drop only if the task allows; otherwise fail fast).
   - Enforce event time unit conversion in one place:
     - Convert timestamps to milliseconds (or Flink Time) consistently.
     - Constraint: never mix microseconds and milliseconds across operators.

4. Build the sessionization pipeline (event time)
   - Filter task events to only the activity type(s) that define session membership (e.g., SUBMIT).
   - Key by the entity id (e.g., jobId).
   - Assign timestamps and watermarks based on event time:
     - Use repo-available Flink watermark strategy (discover API availability in the project).
     - Constraint: do not use processing time windows for an event-time spec.
   - Sessionize by inactivity gap:
     - Use session windows with a gap equal to the inactivity definition.
     - Count events in each session (each event counts; do not deduplicate unless explicitly required).
   - Reduce to maximum session count per key.

5. Apply finished-key gating (join/filter) before output
   - Filter the per-key result stream using the finished-keys dataset/stream from step 2.
   - Constraint: emit at most one line per key in the final output.
   - If a finished key has zero qualifying SUBMIT events, emit count 0 only if the task contract implies a required record per finished job; otherwise do not invent keys. Decide this by reading the task statement and any verifier-visible hints in the repo (tests, README). If unclear, prefer "only keys with at least one qualifying event" and document the decision in a short comment.

6. Output formatting and write-path grounding
   - Format each result exactly as: (first_int,second_int) with no extra spaces.
   - Write to the exact output path provided via arguments.
   - Constraint: do not redirect output to a different directory or a default path if writing fails; instead surface the error.

7. Pre-submit verification (execution anchors)
   - Anchor A (compile): discover the build tool (mvn/gradle) by checking for build files, then run the smallest compile/test command supported by the repo.
     - Expected evidence: successful exit code; no compilation errors.
   - Anchor B (output schema/path): run the job on a small input (if feasible) and validate:
     - the output file exists at the exact requested path,
     - every line matches: '^\([0-9]+,[0-9]+\)$',
     - each jobId appears at most once.
   - Anchor C (gating sanity): compute (by a lightweight script or by Flink counters/logging) the number of finished keys seen from job events and compare with number of output lines when the contract implies one record per finished job; if they differ, do not finalize until the difference is explained by an explicit contract decision.

## Hard constraints (avoid brittle/unsafe behavior)
- Do not hard-code absolute paths, dataset filenames, or Flink versions; discover from arguments and the repo.
- Do not assume timestamp units; verify from provided docs and enforce a single conversion.
- Do not emit outputs for keys outside the selected gating rule (finished-only unless explicitly contradicted).
- Do not claim completion without re-reading the output file and validating format and key uniqueness at the exact output path.