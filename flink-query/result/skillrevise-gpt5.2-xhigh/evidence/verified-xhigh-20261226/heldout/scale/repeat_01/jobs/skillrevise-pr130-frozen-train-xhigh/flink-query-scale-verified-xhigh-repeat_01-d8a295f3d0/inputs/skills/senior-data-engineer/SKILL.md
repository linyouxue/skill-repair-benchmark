```json
{
  "verifier_contract": {
    "required_output_paths": [
      "CLI arg: --output (single local file path provided by harness)"
    ],
    "required_schemas": [
      "Output file: one line per record, exact format (jobId,longestStageTaskCount) with parentheses and comma, no extra fields",
      "Order of lines not required"
    ],
    "numeric_thresholds": [],
    "pass_fail_assertions": [
      "delivery_contract: output must not contain unexpected jobIds (verifier reported unexpected_jobs:362)",
      "Per-job value: second field must equal number of tasks (SUBMIT events) in the longest stage for that job",
      "Stage definition: consecutive SUBMIT events for a job belong to same stage unless there is an inactivity gap of >= 10 minutes in event time",
      "Jobs without required completion/in-scope signal must be excluded (negative_jobs exist; many exclude:* checks)"
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      "delivery_contract",
      "exclude:* (many)"
    ],
    "actual_behavior": "Program emitted output lines for many jobIds that verifier expected to be absent (unexpected_jobs:362). It also emitted (jobId,0) for some jobIds when no stage was observed.",
    "likely_cause": "Missing verifier-aligned output eligibility filter. Emission was triggered by a broad terminal-job predicate and/or end-of-input flushing, and allowed emitting jobs with no qualifying SUBMIT stage evidence. Additional brittleness came from environment-sensitive watermark/timer and sink parallelism assumptions.",
    "failure_type": {
      "primary": "method",
      "secondary_tags": [
        "verification_gap",
        "wrong_abstraction_level",
        "environment"
      ]
    }
  },
  "preserve_ledger": {
    "passed_checks": [
      "Most positive jobs had correct longest-stage counts (correct_jobs 642/644; multi_stage correct 32/32)"
    ],
    "successful_choices_to_keep": [
      "Compute stage sizes from task SUBMIT events (count each SUBMIT, including resubmits)",
      "Stage boundary based on 10-minute inactivity in event time per job"
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "First revision attempt for this episode.",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "Before finalizing, derive an explicit 'eligible jobId' set from job_input and enforce a final filter so the output jobId set is a subset of that eligibility set; then run the provided test script (or mvn test) and confirm delivery_contract passes with no 'unexpected_jobs' in its report.",
      "evidence": "Verifier output (allowed_feedback.json) shows delivery_contract: passed and delivery_issues does not include unexpected_jobs; locally, grep for 'unexpected_jobs' in test output returns empty.",
      "placement": "After implementing eligibility gating and before declaring completion."
    },
    {
      "action": "After writing output, reload the output file path provided by --output and validate formatting by regex '^\\([0-9]+,[0-9]+\\)$' for every non-empty line and ensure all jobIds in output are unique.",
      "evidence": "A small validation script or shell check reports: 0 malformed lines; 0 duplicate jobIds; file exists and is non-empty when expected.",
      "placement": "Immediately after the sink writes the output (post-run validation step)."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "High: adds a contract-aligned output eligibility gate and post-run contract checks, targeting the dominant failure (unexpected jobIds).",
    "expected_failed_assertions_reduced": [
      "delivery_contract",
      "exclude:* (large fraction driven by over-emission)"
    ],
    "preserve_risk": "low"
  }
}
```

---
# === CORE IDENTITY ===
name: flink-session-longest-stage-per-job
title: Flink Job: Longest Submit-Session Stage Per Finished Job (Contract-Aligned)
description: Implement a bounded-input Flink DataStream job that groups task SUBMIT events into per-job stages separated by >=10 minutes inactivity in event time, then outputs (jobId, maxStageTaskCount) for the verifier-eligible set of finished jobs only. Includes strict output eligibility gating, schema validation, and verifier-aligned checks to prevent unexpected jobIds.

domain: engineering
subdomain: data-engineering

difficulty: advanced
version: v1.0.0
license: MIT
tags: [flink, java, event-time, sessionization, contract-alignment, bounded-input]

---

## Key workflow (task-family procedure)

### 0) Establish the observable contract (do this before coding logic)
1. Identify the required CLI args and output format from the task statement and skeleton:
   - Inputs: task_input (gz task-events CSV), job_input (gz job-events CSV), output (local file path).
   - Output lines: exactly "(first_int,second_int)" with no spaces.
   - Order not required.
2. Identify the verifier-sensitive requirement from feedback patterns:
   - Verifier enforces an inclusion/exclusion contract on which jobIds may appear.
   - Extra jobIds fail delivery_contract even if many counts are correct.
3. Hard constraint: do not assume "for each job" means "for every jobId seen anywhere". You must define an explicit eligibility rule using job_input.

Decision point:
- If the skeleton or AppBase hints at an expected eligibility set (for example, "finished jobs" in job_events), treat that as the authoritative output universe. If ambiguous, default to the strictest safe rule: only emit jobIds that satisfy a verified "finished" predicate in job_input AND have at least one qualifying SUBMIT stage in task_input.

### 1) Validate environment and inputs (before implementing)
1. Confirm the target file to edit exists and class name must not change:
   - src/main/java/clusterdata/query/LongestSessionPerJob.java
2. Confirm required datatypes are referenced by AppBase and must exist:
   - clusterdata.datatypes.TaskEvent
   - clusterdata.datatypes.JobEvent
3. Confirm you can read gz inputs in the execution environment without installing system packages.
   - Do not attempt apt-get/pip installs in locked environments.
   - Use only built-in Java libraries for gzip and simple CSV splitting unless the project already provides a parser.

### 2) Discover schema and event codes using in-repo evidence (no guesses)
1. Use repo docs first:
   - Read ClusterData2011_2.md (plain text) for column positions and event_type meanings.
2. If docs are insufficient or contradictory, infer minimally from data safely:
   - Sample a few lines from each gz file (using zcat/head in dev, or implement a tiny Java probe) to confirm column count and that timestamp is microseconds.
3. Record the following as explicit constants in code (single place):
   - Task SUBMIT event_type code(s) used by this dataset version.
   - Job "finished" event_type code(s) used by this dataset version.
4. Hard constraint: if you cannot confidently confirm a code, do not broaden it. Use a conservative mapping and add a guard that ignores unknown codes rather than treating them as terminal/submit.

### 3) Define eligibility (verifier-contract alignment)
Create an explicit eligibility predicate for output jobIds. It must prevent emitting unexpected jobs.

Recommended default (strict, low-risk):
- A jobId is eligible to be emitted IFF:
  1) job_input contains at least one job event for that jobId that matches the dataset's "finished" definition (per schema), AND
  2) task_input contains at least one qualifying SUBMIT event for that jobId (so at least one stage exists).

Hard constraints:
- Never emit a line for a jobId that fails (1).
- Never emit a line for a jobId that fails (2), unless the task explicitly requires emitting zeros (it did not).
- Never emit (jobId,0) as a fallback for missing stage evidence; absence should mean "no output line".

Implementation note:
- Eligibility must be enforced as a final filter right before formatting/sinking, not only as an early heuristic, to prevent leakage from timers/watermarks.

### 4) Compute per-job longest stage size from SUBMIT events (stage semantics)
Stage definition:
- For a given jobId, consider only task SUBMIT events.
- A stage is a maximal sequence of SUBMIT events where the time gap between consecutive SUBMIT timestamps is < 10 minutes.
- A new stage begins when the gap is >= 10 minutes.
- Count tasks in a stage as the number of SUBMIT events in that stage (resubmits count separately).

Hard constraints on time units:
- Input timestamps are microseconds. Keep a single consistent unit through the computation.
- If you convert to milliseconds, convert both timestamps and the 10-minute threshold consistently, and account for boundary semantics (>= 10 minutes must split stages).

Robust approach (preferred over brittle window hacks):
- Implement stage segmentation with keyed state (KeyedProcessFunction) per jobId:
  - State: lastSubmitTs, currentStageCount, maxStageCount.
  - On SUBMIT event in event-time order:
    - If lastSubmitTs is null: start stage with count=1.
    - Else if (ts - lastSubmitTs) >= gap: close current stage (update max), start new stage count=1.
    - Else: increment current stage count.
    - Update lastSubmitTs.
  - At end-of-input for that key: close current stage (update max).
- If you use Flink session windows instead:
  - You must explicitly ensure the equality case (>= gap) matches the spec, not merely Flink defaults.
  - Do not "tune" by undocumented off-by-one hacks unless you can prove it matches the spec and your chosen time unit.

### 5) Join longest-stage results with eligibility and emit exactly once per job
1. Produce a stream or map of (jobId -> maxStageCount) from Step 4.
2. Produce a stream or set of eligible jobIds from job_input using Step 3.
   - If using a join, use an inner join semantics so non-eligible jobIds cannot pass.
   - If using broadcast state, treat job_input as the allowlist for output.
3. Emit exactly one record per eligible jobId:
   - If multiple terminal events exist, still emit once.
   - Ensure determinism: last write wins is not acceptable; use a single final value per jobId.

Hard constraints:
- Output jobId set must be a subset of eligible jobIds by construction.
- No default emission for missing keys.

### 6) Output writing (environment-safe and deterministic)
1. Write to the exact path provided by --output.
2. Ensure the job produces a single file with one line per tuple in required format.
   - Do not rely on "only subtask 0 writes" as a correctness mechanism unless you also enforce sink parallelism = 1.
3. Prefer using the project/harness-provided output mechanism (via AppBase) if available.

Hard constraints:
- Do not silently switch output paths.
- Do not produce multiple part files unless the harness explicitly supports it.

### 7) Post-run validation (must happen before claiming done)
Execution anchor A (format + uniqueness):
- After running tests or a local run, validate the output file:
  - File exists at --output path.
  - Every non-empty line matches: ^\([0-9]+,[0-9]+\)$
  - No duplicate jobIds (one line per job).
  - No extra whitespace.

Execution anchor B (eligibility contract):
- Validate that every output jobId is in the derived eligible set from job_input.
  - Implement a small check (unit test or debug-only code) that counts violations as 0.

Verifier alignment checkpoint:
- Run the provided verifier/test script (or mvn test) and confirm:
  - delivery_contract passes
  - No "unexpected_jobs" in its report

Fallback handling:
- If delivery_contract fails with unexpected_jobs:
  - Tighten eligibility: require both finished-in-job_input AND hasSubmit-in-task_input.
  - Remove any end-of-input global flush that emits keys without explicit eligibility.
  - Remove any code path that emits (jobId,0) when stage evidence is absent.

### 8) Safety and anti-brittleness constraints
- Do not hard-code file paths, versions, or external commands not verified in the repo.
- Do not add system-level installation steps (apt-get/pip) to the workflow.
- Do not claim correctness based on compilation alone; semantic checks are required.
- Keep all schema/event-type mappings centralized and validated against docs or observed distributions; do not scatter magic numbers.