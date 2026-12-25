---
# === CORE IDENTITY ===
name: flink-session-longest-stage-per-job
title: Flink Job: Longest Submit-Session Stage Per Job With Verifier-Aligned Output Universe
description: Implement a bounded-input Flink DataStream job that groups task SUBMIT events into per-job stages separated by >=10 minutes inactivity in event time, then outputs (jobId, maxStageSubmitCount) only for the verifier-eligible jobId universe. Includes strict output schema checks, verifier-aligned eligibility gating, and post-run validation to prevent emitting unexpected jobIds.

domain: engineering
subdomain: data-engineering

difficulty: advanced
version: v1.1.0
license: MIT
tags: [flink, java, event-time, sessionization, contract-alignment, bounded-input]

---

## Key workflow (task-family procedure)

### 0) Establish the observable contract (do this before coding logic)
1. Identify required CLI args and output format:
   - Inputs: task_input (gz task-events CSV), job_input (gz job-events CSV), output (local file path).
   - Output: one line per record, exactly "(jobId,longestStageTaskCount)" with no spaces.
   - Order of lines not required.
2. Verifier-sensitive requirement:
   - The verifier enforces an inclusion/exclusion contract on which jobIds may appear. Emitting extra jobIds fails delivery_contract (unexpected_jobs) even if per-job counts are correct.
3. Hard constraint:
   - "For each job" does NOT mean "for every jobId observed". You must align the output jobId universe to the verifier.

Decision point:
- If the verifier or provided tests imply some jobIds must be excluded, treat output-universe alignment as the primary correctness requirement. Do not proceed with a broad "terminal job" heuristic.

### 1) Validate environment and required project hooks (before implementation)
1. Confirm the target class and datatypes exist and names must not change:
   - src/main/java/clusterdata/query/LongestSessionPerJob.java
   - clusterdata.datatypes.TaskEvent
   - clusterdata.datatypes.JobEvent
2. Confirm how the harness runs the job:
   - Prefer running the repository tests/verifier rather than mvn exec:java (many Flink projects use provided-scope runtime deps that break mvn exec locally).
3. Do not attempt system package installs (apt-get) or Python package installs to parse PDFs. Use repo text docs and data sampling instead.

### 2) Discover input schemas and event-type meanings using repo-visible evidence
1. Use repo docs first (preferred):
   - Read ClusterData2011_2.md for column order and event type meanings.
2. Confirm with data sampling if needed:
   - Read a few lines from each gz file to confirm the number of CSV columns and that timestamps are microseconds.
3. Hard constraint:
   - Do not hard-code event type codes (eg, SUBMIT=0 or FINISH=4) unless you can cite repo docs or observed evidence. Centralize mappings in one place and treat unknown codes as "ignore" rather than broadening eligibility.

### 3) Derive verifier-aligned output eligibility (explicit allowlist)
Goal: prevent unexpected jobIds.

1. Build an explicit eligibleJobId allowlist from job_input.
   - Eligibility must be derived from fields available in job_input (and any schema-defined constraints), not from task_input.
   - If the schema defines a "job finished" event type, use that exact definition. Do NOT broaden to "terminal" (fail/kill/lost) unless the schema explicitly says those count as finished for this query.
   - If job_input has additional fields that define in-scope records (eg, missing_info), incorporate them as defined by schema.
2. Enforce eligibility as a final gate:
   - No record may be emitted unless jobId is in eligibleJobId.
   - This must be enforced immediately before formatting/sinking (final filter), so no timer/end-of-input flushing can leak non-eligible jobIds.

Decision point (zeros):
- Do not assume "no stage evidence means omit" or "never output zeros".
  - Evidence shows some eligible jobs may legitimately have output count 0.
  - Emit (jobId,0) only when you have verifier-aligned evidence that the jobId is eligible but has no qualifying SUBMIT events in task_input (eg, eligibleJobId contains the jobId and submit count is absent/zero). Otherwise omit.

### 4) Compute per-job longest stage size from task SUBMIT events (stage semantics)
Stage definition:
- For a given jobId, consider only task SUBMIT events.
- A stage is a maximal sequence of SUBMIT events where the time gap between consecutive SUBMIT timestamps is < 10 minutes.
- A new stage begins when the gap is >= 10 minutes.
- Count tasks in a stage as the number of SUBMIT events (resubmits count separately).

Hard constraints:
- Timestamps are microseconds. Keep microseconds for comparisons, including the 10-minute threshold.
- Implement the boundary exactly: gapMicros = 10 * 60 * 1_000_000; split when (ts - lastTs) >= gapMicros.

Robust approach:
- Use keyed state per jobId (KeyedProcessFunction or equivalent):
  - State: lastSubmitTsMicros, currentStageCount, maxStageCount.
  - On each SUBMIT event:
    - If lastSubmitTs is null: start stage, currentStageCount=1.
    - Else if (ts - lastSubmitTs) >= gapMicros: maxStageCount = max(maxStageCount, currentStageCount); start new stage with currentStageCount=1.
    - Else: currentStageCount++.
    - Update lastSubmitTs.
  - At end-of-input: close stage with maxStageCount = max(maxStageCount, currentStageCount).
- Avoid session-window "gap minus 1" hacks. If you use Flink session windows, prove the >= boundary matches the spec in microseconds.

### 5) Combine stage results with eligibility and emit exactly one row per eligible job
1. Compute maxStageCountByJob from task_input SUBMITs (Step 4).
2. Compute eligibleJobId set from job_input (Step 3).
3. Produce final output rows by enforcing:
   - Only jobIds in eligibleJobId may appear in output.
   - If a jobId is eligible but has no SUBMITs, decide emission policy per the "zeros" decision point in Step 3.
4. Ensure exactly one output record per emitted jobId.
   - If job_input has multiple finish events for the same jobId, still emit once.

Hard constraint:
- Never emit a jobId that is not in eligibleJobId. If you cannot build eligibleJobId confidently, fail closed (emit nothing) and fix eligibility derivation before proceeding.

### 6) Output writing (environment-safe and deterministic)
1. Write to the exact path provided by --output.
2. Ensure a single output file is produced at that path (not a directory of part files) as required by the harness.
   - If using a parallel sink that writes part files, explicitly set sink parallelism to 1 or use a single-file sink provided by the project harness/AppBase.

Hard constraints:
- Do not change output paths.
- Do not write extra debug output into the output file.

### 7) Post-run validation (must happen before claiming done)
Execution anchor: schema and path validation
- After the job run, validate the output file at the exact --output path:
  - File exists and is readable.
  - Every non-empty line matches: ^\([0-9]+,[0-9]+\)$
  - jobIds are unique (no duplicates).

Execution anchor: verifier-aligned output universe check
- Run the repository verifier/test harness and confirm:
  - delivery_contract passes
  - there is no 'unexpected_jobs' in the report

Fallback handling if verifier reports unexpected_jobs:
- Treat as a hard failure of eligibility gating.
- Tighten eligibility derivation from job_input:
  - Remove broad "terminal" predicates.
  - Add any schema-required in-scope filters (eg, missing_info) you skipped.
- Ensure eligibility is enforced as the final filter right before sink (not only upstream).

### 8) Safety and anti-brittleness constraints
- Do not hard-code file paths, versions, or external commands not verified in the repo.
- Do not depend on tools not guaranteed in the environment (pdftotext, pip, etc.).
- Centralize event-type mappings and schema indices in one place; validate against docs or observed column counts.
- Do not claim correctness from compilation alone; passing delivery_contract (no unexpected_jobs) is required.