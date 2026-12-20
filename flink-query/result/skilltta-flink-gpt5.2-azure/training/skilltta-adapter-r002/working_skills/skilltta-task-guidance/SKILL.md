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
Flink file sources like `env.readTextFile(path)` typically decompress `.gz` transparently.

### Implement minimal datatypes
`AppBase` expects POJOs under `clusterdata.datatypes` (e.g., `TaskEvent`, `JobEvent`). For this query you only need:

- Task events: `timestamp`, `jobId`, `eventType`
- Job events: `timestamp`, `jobId`, `eventType`

### Timestamp unit: keep microseconds to avoid boundary bugs
The trace timestamps are in **microseconds**.

Even though Flink conventionally uses **milliseconds**, Flink’s event-time windowing ultimately compares raw `long` timestamps. You can safely keep timestamps in **microseconds** as your internal event-time unit *as long as you use the same unit everywhere*.

Keeping microseconds avoids off-by-~1ms session splits/merges when SUBMIT events land extremely close to the 10-minute inactivity threshold.

---

## 2) Filter to SUBMIT events

Stages are defined only by **task SUBMIT** events.

From the trace schema, event types are integer-coded. Confirm the numeric code for `SUBMIT` in `format.pdf` / `ClusterData2011_2.md`, then:

- Parse each line into `TaskEvent`
- `filter(e -> e.eventType == SUBMIT_CODE)`

---

## 3) Event time + watermarks (bounded input)

Even though the input is a bounded file, you still want **event-time session windows**.

1. Assign event timestamps from the parsed timestamp field.
2. Choose a watermark strategy that matches your timestamp unit.

Recommended (if the trace file is time-sorted, which is common for these parts):

```java
WatermarkStrategy.<TaskEvent>forMonotonousTimestamps()
  .withTimestampAssigner((e, ts) -> e.timestampMicros);
```

If you cannot assume monotonic ordering, use a bounded out-of-orderness watermark generator **in microseconds** (avoid `Duration` helpers that convert to milliseconds unless your timestamps are actually milliseconds).

---

## 4) Build stages with a 10-minute inactivity gap (watch the boundary condition)

Key requirement: a stage ends after **10 minutes of inactivity** (no SUBMITs). That means:

- If the gap between two SUBMIT events is **< 10 minutes** ⇒ same stage
- If the gap is **≥ 10 minutes** ⇒ new stage

### Why this matters in Flink
Flink’s session windows are merged when windows overlap. With a gap `G`, two events at `t1` and `t2` merge if:

- `t2 - t1 <= G`

So using `G = 10 minutes` would merge events **exactly 10 minutes apart**, which is *not* what the “10 minutes of inactivity ends a stage” definition implies.

### Recommended implementation (microseconds, strict `< 10 minutes`)
Keep timestamps in microseconds and set the session gap to **10 minutes minus 1 microsecond**:

```java
long TEN_MINUTES_US = 10L * 60 * 1_000_000;
long SESSION_GAP_US = TEN_MINUTES_US - 1; // enforce strict < 10 minutes
```

Then:

```java
.keyBy(TaskEvent::getJobId)
.window(EventTimeSessionWindows.withGap(Time.milliseconds(SESSION_GAP_US)))
.aggregate(...)  // count SUBMIT events per session
```

`Time.milliseconds(...)` is just a convenient way to pass a `long` to the window assigner; the important part is that `SESSION_GAP_US` uses the same unit as your timestamps.

(Alternative) If you insist on converting to milliseconds, prefer rounding and still subtract 1ms for the strict boundary, but note this can still be off in rare edge cases.

---

## 5) Per job, take the maximum session count

After sessionization you get one record per `(jobId, stage)` with a `stageCount`.

Then compute, per job:

- `keyBy(jobId)`
- reduce (or aggregate) to keep the **maximum** `stageCount`

Result: exactly one `(jobId, maxStageCount)` per job (for jobs that had at least one SUBMIT event).

---

## 6) Only output jobs that finished (required)

The prompt states “once the job has finished”, and evaluators commonly treat unfinished jobs as **ineligible**.

### Derive finished jobIds
From `job_events`:

- Parse `JobEvent`
- Filter to the `JOB_FINISH` eventType (confirm code from schema docs)
- Map to `jobId`
- `distinct()`

### Apply finished filter with **inner semantics**
Do **not** perform a left/outer join from jobIds → counts, because that produces unwanted `(jobId,0)` rows.

Instead, keep only the intersection:

- job finished **AND**
- job has a computed `maxStageCount` from task SUBMIT sessions

Implementation patterns:
- Broadcast the finished-jobId stream and filter the `(jobId,maxStageCount)` stream with broadcast state.
- Or use the Table API and an **INNER JOIN** between finished jobs and session results.
- Or any equivalent approach that does **not** create default 0 outputs.

---

## 7) Output formatting and single-file sink

Required format per line: `(first_int,second_int)`.

Practical way:
- Use a Flink `Tuple2` so `toString()` prints exactly `(f0,f1)`.
- Force sink parallelism to `1` if the checker expects a single output file at the provided path.
- Use overwrite mode if your sink supports it.

---

## 8) Common pitfalls checklist

- **Unexpected jobIds in output**: usually means you forgot to filter to finished jobs (or used outer join semantics).
- **Spurious `(jobId,0)` rows**: caused by left join / union with default values; avoid.
- **Microseconds vs milliseconds**: truncating `micros / 1000` can shift gaps by ~1ms; keep microseconds if boundary correctness matters.
- **Session boundary at exactly 10 minutes**: Flink merges at `<= gap`; use `gap = threshold - 1 unit` to implement “inactivity ≥ threshold ends stage”.
- **Watermarks**: overly aggressive watermarks can drop late events and undercount. Use a strategy consistent with the input ordering.
