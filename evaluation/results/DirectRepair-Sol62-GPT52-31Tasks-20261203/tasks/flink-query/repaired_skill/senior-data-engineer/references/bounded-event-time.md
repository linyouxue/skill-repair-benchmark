# Bounded event-time session queries

Use this workflow when two finite inputs describe activity and the lifecycle of the same key. A build and a successful run are smoke tests, not a correctness oracle.

## 1. Establish the contract from the task and schema

| Decision | Questions to resolve before coding |
|---|---|
| Activity | Which source and event code qualify? Is a row an attempt, a distinct entity, or an update? |
| Completion | Does the request mean normal completion or any terminal outcome? Is completion required in the supplied slice? If a key can finish multiple times, which completion or lifecycle does one result represent? |
| Event time | What are the raw units and width? Which order is guaranteed within files, and what is the tie policy across inputs? Are there sentinel times? |
| Sessions | Is the gap inclusive? Does completion finalize the active stage? Are rows after completion excluded? Is the maximum by count or elapsed time? |
| Output domain | A maximum over observed stages can be absent; an explicit “every completed key, even if empty” requires a completion-driven result with a defined default such as zero. Do not conflate these contracts. |

### Example: a Google ClusterData 2011-2 trace slice

Check the local `format.pdf` and `ClusterData2011_2.md` before using this mapping. In the v2.1 format, CSVs are gzip-compressed, headerless, sorted per file by timestamp, and fields do not contain commas or quotes. Preserve empty fields (e.g., Java `split(",", -1)`); “missing info” is usually empty. Read these zero-based positions:

| Table | timestamp | job ID | task index | event type |
|---|---:|---:|---:|---:|
| `task_events` | 0 | 2 | 3 | 5 |
| `job_events` | 0 | 2 | — | 3 |

The PDF defines `SUBMIT(0)` as becoming eligible for scheduling and `FINISH(4)` as normal completion. `KILL(5)` is cancellation; `FAIL(3)`, `EVICT(2)` and `LOST(6)` are not normal completion. The trace also allows resubmission after non-normal events. For “once the job has finished,” use the **job** `FINISH` event, not task finishes, and don't add `KILL` to make incomplete jobs produce output. A finished job may have no submit in the slice because job and task histories span trace shards. For a query for the largest observed stage, prefer a nonempty-stage result and explicitly document the policy; if the request defines every completed key as the output domain with an empty count, drive the result from finishes and emit zero. Do not infer either policy from row presence alone. Timestamps and job IDs require `long`; `0` and `Long.MAX_VALUE` are trace sentinel times. Don't shift, discard or do arithmetic on sentinel values without deciding what the query requires for them.

## 2. Pick an implementation that is invariant to source interleaving

**Finite inputs, result at EOF is acceptable.** A straightforward Flink DataStream design is a keyed connected operator:

- Parse each input on a bounded source and filter it by the appropriate event type. Preserve the starter's package, argument names, build and test hooks. For generic legacy sources, supply type info explicitly (`.returns(TaskEvent.class)` or `Types.POJO(...)` where appropriate). A Flink POJO can have public fields and a public no-arg constructor.
- Use keyed `ListState<Long>` of raw activity times, or `MapState<Long, Long>` counting multiplicities by timestamp. Store the applicable completion time in `ValueState<Long>` (e.g., earliest qualifying finish if the contract treats a key as one lifetime). Preserve timestamp multiplicities. Don't collapse multiple submits at the same microsecond or deduplicate by task ID.
- In streaming execution with finite sources, one way to finalize is to register a single event-time timer at `Long.MAX_VALUE` for each key with a completion, using the final watermark to wait for **both** inputs. Use no intermediate watermarks if only EOF is needed; confirm the chosen source/operator chain forwards a final watermark in the target Flink version, including when one input is empty. Legacy `SourceFunction`s normally emit it on normal finite exit in streaming mode. Do not switch legacy `addSource` blindly to `BATCH`; its boundedness may not be declared to Flink. If EOF is not propagated in your API, use explicitly bounded sources and a batch grouping/sort, or an explicit bounded chronological merge. EOF by itself is never a qualifying completion record.
- At finalization, keep raw submit timestamps at or before the chosen finish (specify how equal timestamps are handled). Sort these timestamps for the key. Scan once: reset the stage count if the consecutive gap is at least the inactivity threshold, add the next event (or its multiplicity), and update the maximum. This includes the open stage at finish. Emit at most once per key, according to the empty-stage policy, and clear state. Keep one input task row per attempt, not one per distinct task index.
- The buffered approach costs memory proportional to observations (or distinct timestamps). For large **verified sorted** files, a chronological two-way merge or a batch shuffle/sort by `(key, time)` avoids retaining all submissions in keyed memory. An explicit merge must process activity before completion at equal times if ties are inclusive. Do not use file read or task arrival order as a substitute for such a merge.

**A true streaming query needs timely output.** Use a watermark contract from both inputs, buffer pending events and consume them in timestamp order, and finalize only when both inputs have passed the selected completion. Inclusive ties require every activity row at the completion timestamp to have been processed. Watermark timers run after `processElement`; a naïve running counter can already include timestamp 120 when a completion at 100 arrives. Declaring both inputs individually monotonic doesn't prevent this. If using Flink session windows, inspect the actual merging and closing rules for the pinned version (especially touching window endpoints), keep sub-millisecond precision if it changes the answer, and don't drop a valid last stage merely because its natural timeout is after the finish timestamp. Avoid a global reduce that writes intermediate maxima when only one final output is wanted.

**File output.** A file sink may create a directory of part files, even if the job succeeds. Verify the API actually produces one local file if required. Use a compatible single-parallelism text writer with an explicit charset; write exactly `(key,count)` with no spaces for this format. Check behavior with no rows and when paths already exist. If using a starter sink injection hook, agree on the type it receives; keep the logical result typed until file serialization where practical.

## 3. Verify results, not just execution

Start with tiny hand-expected fixtures and write them as actual gzip CSVs. Include two keys interleaved, more than one stage for a key, stages ranked differently by duration and count, gaps at `gap-1`, `gap`, and `gap+1`, a non-activity event inside a gap, a resubmission of the same task index, multiple activity rows at one time, a sub-millisecond finish tie or cutoff, a finish just after the last submit, an activity after finish that arrives first, and a key with only a nonqualifying completion. Cover a completion with no activity and an activity-only key, and a 64-bit ID. Test both source skew and an empty input. Assert the complete results and that no key appears twice.

Use [check_keyed_sessions.py](../scripts/check_keyed_sessions.py) as an **independent**, small-data sort-and-scan oracle for the following contract: one result per key, earliest selected completion, inclusive completion cutoff, split at gap equality, count every selected activity row. The selection and empty-key policy are explicit parameters. Adapt the reference method if your user's contract is different. Using a separately written oracle helps find bugs, but neither a passing comparison nor a test runner exit status proves your interpretation of the task; confirm that interpretation with the schema and hand-expected fixtures first.

Example with the trace format above (replace paths; use `zero` only for the completion-driven empty-row contract):

```bash
python3 scripts/check_keyed_sessions.py \
  --activity-input "$TASK_INPUT" --activity-columns 0,2,5 --activity-code 0 \
  --completion-input "$JOB_INPUT" --completion-columns 0,2,3 --completion-code 4 \
  --gap 600000000 --empty-keys omit --actual "$OUTPUT_FILE"
```

Omit `--actual` to emit sorted reference tuples to stdout; profiling goes to stderr. The checker reports event-type distributions, timestamp regressions, selected completions, activity excluded before the aggregation, and the number of keys with zero, one or multiple stages. With `--actual` it checks exact tuple syntax, duplicate keys, missing and extra keys, and wrong counts independently of row order. Read the mismatch class before changing the implementation:

- **Extra or missing keys:** check the finish predicate, empty-stage policy and key width before tuning timestamps. Examine the differing keys' job events and whether they have an observed submit. Job cardinality can be wrong even when every intersecting count is right.
- **Wrong counts for common keys:** compare sorted submits for a few differing keys; check gap units/equality, finish cutoff, inclusion of the last stage, dropping of valid input or repeated attempts, and arrival-order dependence.
- **Intermittently wrong results:** vary parallelism, input order or source speed. A watermark only constrains when results are ready, not the order at which earlier callbacks changed state.
- **Format errors or no output:** check the file path/output shape, source boundedness and final-watermark propagation. `mvn package` validates none of these. Validate the actual jar through the required Flink CLI or local execution path, and be explicit about any untested build/runtime version.
