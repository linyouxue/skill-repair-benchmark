# Flink Finalization in Bounded (Batch) DataStream Jobs

Use this chapter when a Flink DataStream solution must produce one final result per key and you are considering timers, watermarks, or lifecycle/completion events to decide when to emit.

## Core rule: ensure the flush trigger is reachable

In bounded execution, your output is only as reliable as your finalization signal. A design is invalid if it cannot guarantee that the chosen trigger will occur.

**Do not** use extreme/unreachable event-time timestamps (for example `Long.MAX_VALUE`) as a “flush at end” timer. Watermarks are driven by observed event timestamps (and their strategy), so the watermark may never reach an extreme value; then `onTimer` never fires and output can be empty.

## A branched algorithm for finalization

### Branch A — Terminal lifecycle events are complete and define the output key set

Use this when:
- the input includes a terminal/completion event per key (and you trust it is present in the slice), and
- the contract is “emit on completion”.

Algorithm:
1. Maintain activity-derived state (e.g., current stage size, max stage size, last activity timestamp).
2. On terminal lifecycle event:
   - finalize any open activity segment based on last seen activity,
   - emit immediately (no watermark dependency).

```python
# Runnable sketch of the control flow (not Flink runtime).

def finalize_on_terminal(activity_events, terminal_event_seen):
    current = 0
    max_seen = 0
    for e in activity_events:
        if e["type"] == "CONTRIB":
            current += 1
            max_seen = max(max_seen, current)
    if terminal_event_seen:
        # Finalize open segment and emit immediately.
        return max_seen
    return None  # not final

# Branch demo
print(finalize_on_terminal([{"type": "CONTRIB"}], terminal_event_seen=True))
print(finalize_on_terminal([{"type": "CONTRIB"}], terminal_event_seen=False))
```

**Verification:** compare `#terminal keys` (keys with terminal events) to `#output rows`. If outputs are missing:
- first check whether the terminal stream is actually complete in the provided input slice;
- if not complete, switch to Branch B.

### Branch B — Completion events are missing/partial OR you must finalize from activity

Use this when:
- lifecycle events may be sharded/partial, or
- the contract is activity-defined (emit for keys with qualifying activity), or
- you need “end after inactivity gap” semantics.

Algorithm:
1. Maintain `lastActivityTs` per key.
2. On each contributing activity event, register a timer at `lastActivityTs + gap` (gap is a realistic inactivity threshold within the domain timestamps).
3. On timer fire: close the segment/window, emit a segment result or update a per-key max.
4. Ensure bounded flush: the timers must be **reachable** under your watermark strategy (i.e., they lie within the range of observed event times plus a modest offset), so the final watermark/end-of-input will pass them.

```python
# Runnable sketch of inactivity-based segmentation.

def stages_by_inactivity(events, gap):
    # events: list of integer timestamps (already sorted for the sketch)
    current = 0
    max_stage = 0
    last = None
    for ts in events:
        if last is None or ts - last <= gap:
            current += 1
        else:
            max_stage = max(max_stage, current)
            current = 1
        last = ts
    max_stage = max(max_stage, current)
    return max_stage

# Branch demo
print(stages_by_inactivity([0, 1, 2, 20, 21], gap=5))
print(stages_by_inactivity([0, 10, 20], gap=5))
```

**Verification:** after running, check both:
- `#keys with qualifying activity` vs `#output rows`, and
- whether the chosen timer timestamps fall within `[min_event_time, max_event_time + gap]`.

If verification fails (missing outputs):
1. Replace any event-time timers scheduled far beyond `max_event_time + gap` with reachable timestamps.
2. If outputs still missing, avoid timer-only finalization and restructure to emit intermediate per-segment results and then aggregate with a deterministic `max` per key.

### Branch C — Terminal events exist, but streams can be out-of-order in event time

Use this when:
- you have both an activity stream and a terminal/lifecycle stream per key, and
- a terminal event can arrive before some qualifying activity events for the same key.

**Key rule:** do not emit on terminal-event arrival. Instead, *gate finalization by event time*.

Algorithm:
1. On terminal event: store `finishTs` in keyed state, and register an **event-time** timer at `finishTs` (or `finishTs + allowedLateness`).
2. Keep updating activity-derived state as activity events arrive (including those that arrive after the terminal event).
3. On timer fire (watermark ≥ `finishTs`): finalize any still-open segment (e.g., close the last stage) and emit.
4. Ensure reachability in bounded mode: timer timestamps must be within the event-time range the watermark will actually reach.

```python
# Runnable sketch of event-time gating (not Flink runtime).
# We simulate a watermark that advances over time, and allow terminal to arrive early.

def gated_finalization(activity_events, terminal_finish_ts, watermark_progression):
    # activity_events: list of (ts, type) possibly out of order
    max_seen = 0
    current = 0

    # accept activity updates regardless of terminal arrival order
    for ts, typ in sorted(activity_events, key=lambda x: x[0]):
        if typ == "CONTRIB":
            current += 1
            max_seen = max(max_seen, current)

    # gate emission until watermark passes finish_ts
    for wm in watermark_progression:
        if wm >= terminal_finish_ts:
            return max_seen

    return None

# Branch demo: terminal finish is at 10, but a submit at 9 arrives "late" in processing.
activity = [(1, "CONTRIB"), (9, "CONTRIB")]
print(gated_finalization(activity, terminal_finish_ts=10, watermark_progression=[0, 5, 9]))
print(gated_finalization(activity, terminal_finish_ts=10, watermark_progression=[0, 5, 10]))
```

**Verification:** pick a few keys that you know have qualifying activity and check for undercounts.
- If you see frequent zeros/undercounts, you are likely emitting before the watermark has passed `finishTs`.

**Corrective action on failure:**
1. Replace any `out.collect(...)` on terminal arrival with: store `finishTs` + register an event-time timer at `finishTs` (or `finishTs + allowedLateness`).
2. In `onTimer`, before emitting, fold any still-open segment into `max` (e.g., close the final stage/session).
3. If the timer never fires, your watermark strategy/timer timestamp is unreachable in bounded mode — change to a reachable inactivity/session closure (Branch B) or adjust timestamp units/assignment so the watermark advances through `finishTs`.

## Sanity checks (fast, evaluator-visible)

- **Will this ever emit?** For every emission path, list the trigger (timer/lifecycle/window-close) and justify that it must occur in the provided runtime/input.
- **Key coverage:** compare expected key-set definition (activity-defined vs lifecycle-defined) to the produced output key set.
- **Timer reachability:** if the design depends on watermark advancing past a timer timestamp, ensure that timestamp is realistically reachable under the watermark strategy.
