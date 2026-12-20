---
name: skilltta-task-guidance
---

# Flink task guidance: sessionize task SUBMIT events per job and output the longest stage size

## Goal (restate precisely)
For each `jobId` that **finishes** (i.e., has a **JOB_FINISH** event in the provided `job_events` file), you need to:

1. Consider only **task SUBMIT events** for that job.
2. Split those SUBMIT events into **stages** (a.k.a. sessions) using **event time**:
   - A new stage starts after an **inactivity gap of 10 minutes or more** with **no SUBMIT events** for that job.
3. Count how many SUBMIT events fall into each stage.
4. Output `(jobId, longestStageTaskCount)`.

Notes:
- Count **every SUBMIT row**; if a task is resubmitted, it counts again.
- Do **not** emit default rows like `(jobId,0)`; only emit when you have at least one SUBMIT event *and* the job finished.

---

## 1) Parsing gzipped CSV into minimal POJOs

### Read `.csv.gz`
Flink file sources like `env.readTextFile(path)` commonly decompress `.gz` transparently.

### Implement minimal datatypes
`AppBase` expects POJOs under `clusterdata.datatypes` (e.g., `TaskEvent`, `JobEvent`). For this query you only need:

- Task events: `timestamp`, `jobId`, `eventType`
- Job events: `timestamp`, `jobId`, `eventType`

### Timestamp unit: microseconds vs milliseconds (important)
The trace timestamps are in **microseconds**.

Flink stores event-time timestamps as a raw `long`, but many convenience APIs (notably `Time` in window gaps and `Duration` in some watermark helpers) are **milliseconds**. If you keep timestamps in microseconds, avoid APIs that implicitly assume milliseconds or you will silently scale gaps/watermarks by 1000×.

This task has rare edge cases very close to the 10-minute boundary; using microseconds end-to-end (without millisecond-only APIs) is the safest way to match expected results.

---

## 2) Filter to SUBMIT events

Stages are defined only by **task SUBMIT** events.

From the trace schema, event types are integer-coded. Confirm the numeric code for `SUBMIT` in `format.pdf` / `ClusterData2011_2.md`, then:

- Parse each line into `TaskEvent`
- `filter(e -> e.eventType == SUBMIT_CODE)`

---

## 3) Event time + watermarks (bounded input)

Even though the input is a bounded file, event-time is still useful (especially if you use timers or event-time joins).

If the trace part file is time-sorted (common), you can use a monotonic watermark strategy (works with microseconds because it does not use `Duration`):

```java
WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
  .withTimestampAssigner((e, ts) -> e.timestampMicros);
```

If you cannot assume monotonic ordering and you want to keep **microseconds**, implement a custom watermark generator where the out-of-orderness is expressed in **microseconds**.

(Alternative) Convert timestamps to **milliseconds** first, then you can safely use `forBoundedOutOfOrderness(Duration.ofSeconds(...))`.

---

## 4) Build stages with a 10-minute inactivity gap (watch the boundary condition)

Key requirement: a stage ends after **10 minutes of inactivity** (no SUBMITs). That means:

- If the gap between two SUBMIT events is **< 10 minutes** ⇒ same stage
- If the gap is **≥ 10 minutes** ⇒ new stage

### Why naive `EventTimeSessionWindows` can be wrong here
- `EventTimeSessionWindows.withGap(...)` takes a gap as `Time` (milliseconds).
- If you keep timestamps in **microseconds** but pass a microsecond gap via `Time.milliseconds(...)`, the gap becomes **1000× too large** (because `Time` is milliseconds).
- If you convert `micros -> millis` with truncation, a very small set of jobs can split/merge incorrectly near the 10-minute threshold.

### Recommended approach: keyed state machine in microseconds (no session windows)
Because stage boundaries depend on per-job gaps between consecutive SUBMIT timestamps, you can compute stages exactly with keyed state:

- Key the SUBMIT stream by `jobId`.
- Maintain per job:
  - `lastSubmitTsUs` (long)
  - `currentStageCount` (int)
  - `maxStageCount` (int)

For each SUBMIT event at `tsUs` (assuming per-job timestamps are nondecreasing in the input part file):

- If `lastSubmitTsUs` is set and `tsUs - lastSubmitTsUs >= TEN_MINUTES_US`:
  - finalize previous stage: `maxStageCount = max(maxStageCount, currentStageCount)`
  - start a new stage: `currentStageCount = 0`
- Count this submit: `currentStageCount++`
- Update `lastSubmitTsUs = tsUs`

When the job is considered done (see finished-job gating below) or at end-of-input, finalize the last open stage:

- `maxStageCount = max(maxStageCount, currentStageCount)`

This implements the boundary **exactly** in microseconds and avoids all millisecond rounding artifacts.

### If you still use session windows (millisecond-based)
If you choose `EventTimeSessionWindows` for simplicity, you must convert timestamps to milliseconds and enforce the strict boundary with a gap of `10min - 1ms`:

- `tsMs = floor(tsUs / 1000)`
- `gapMs = 10*60*1000 - 1`

This is simpler but can still be wrong for rare microsecond boundary cases; the keyed microsecond approach is preferred when correctness matters.

---

## 5) Per job, take the maximum session count

- If you implement the keyed state machine above, you already have `maxStageCount` per job.
- If you output one record per stage (e.g., from windowing), then compute `max(stageCount)` per job with a keyed reduce/aggregate.

---

## 6) Only output jobs that finished (required) — use inner semantics

The prompt states “once the job has finished”, and the evaluator commonly treats unfinished jobs as **ineligible**.

### Derive finished jobIds
From `job_events`:

- Parse `JobEvent`
- Filter to the `JOB_FINISH` eventType (confirm the numeric code from schema docs)
- Map to `jobId`
- `distinct()`

### Apply finished filter with inner semantics (avoid `(jobId,0)`)
Do **not** perform a left/outer join from finished jobIds → counts; that produces unwanted `(jobId,0)` rows and many unexpected jobIds.

You want the intersection:

- job finished **AND**
- job has at least one task SUBMIT stage count

Implementation patterns:

1) **KeyedCoProcessFunction (robust; prevents unexpected jobIds and 0 rows)**
   - Stream A: task SUBMIT events (keyed by `jobId`) updating the stage/max state.
   - Stream B: job FINISH events (keyed by `jobId`).
   - When a FINISH arrives:
     - finalize the current stage into `maxStageCount`
     - if `maxStageCount > 0`, emit `(jobId, maxStageCount)`
     - clear state for that key
   - If you are concerned about source interleaving (finish arriving before some task events), register an **event-time timer** at the finish timestamp and only emit when the watermark has passed it.

2) **Broadcast finished-jobId set and filter results (also OK if results are emitted only after both inputs are complete)**
   - Broadcast `finishedJobIds`.
   - Filter the `(jobId, maxStageCount)` stream using broadcast state.
   - Ensure you never create default/empty outputs for jobIds that have no SUBMIT-derived result.

---

## 7) Output formatting and single-file sink

Required format per line: `(first_int,second_int)`.

Practical way:
- Use a Flink `Tuple2<Long,Integer>` so `toString()` prints exactly `(f0,f1)`.
- Force sink parallelism to `1` if the checker expects a single output artifact for the provided path.
- Use overwrite mode if your sink supports it.

---

## 8) Common pitfalls checklist

- **Unexpected jobIds in output**: usually means you forgot to filter to finished jobs or used outer/left join semantics.
- **Spurious `(jobId,0)` rows**: caused by left join / union with default values; avoid.
- **Microseconds vs milliseconds**:
  - Do not pass microsecond values into `Time.milliseconds(...)` / `Time.minutes(...)` and expect microsecond behavior.
  - Truncating `micros / 1000` can flip a tiny set of boundary cases; prefer a microsecond keyed state machine if you need exactness.
- **Session boundary at exactly 10 minutes**: new stage must start when the gap is **≥ 10 minutes**.
- **Watermarks**: if you rely on event-time timers/joins, make sure your watermark strategy matches your timestamp unit (avoid millisecond `Duration` helpers unless you also convert timestamps to milliseconds).
