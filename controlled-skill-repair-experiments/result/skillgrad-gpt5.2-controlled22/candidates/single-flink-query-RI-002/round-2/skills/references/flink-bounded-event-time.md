# Flink bounded event-time: deterministic completeness for final per-key outputs

Use this chapter when you have **finite inputs** and must emit a **single final result per key** derived from event-time windowed aggregates and/or lifecycle events (START/FINISH), especially when tempted to use `connect()` + `CoProcessFunction` timers.

## Why “finish_time + gap timer” is not a completeness proof

In Flink, event-time **window emission** happens when the operator watermark passes the window end. With session windows, the “end” is data-dependent.

In pipelines that connect two event-time streams, the downstream operator watermark is typically bounded by **both** input watermarks. If one input becomes idle or lags, the effective watermark may stall. Consequences:

- a registered event-time timer may **never fire** (no output for some keys), or
- it fires before late-emitting window results arrive (undercounted maxima).

## Procedure: build a bounded design whose correctness follows from end-of-input

Goal: compute the per-key windowed aggregates, reduce to a per-key final statistic, then apply completion filtering by joining/intersecting with terminal keys.

### Step 1 — Compute session-window aggregates from activity stream

Compute counts (or other metrics) per key per session window.

### Step 2 — Reduce to a per-key max (or other final statistic)

Compute the final per-key value from the set of window results.

### Step 3 — Apply completion gating via key-set intersection (not timers)

Use lifecycle/terminal events to define which keys are eligible to output, but avoid assuming their timestamps imply that all activity-derived windows have emitted.

### Runnable Python model (logic simulator)

This is a **reference model** you can run to sanity-check the intended semantics on small fixtures.

```python
from collections import defaultdict


def sessionize_counts(events, gap_ms):
    """events: list[(key, event_time_ms)]"""
    events = sorted(events, key=lambda x: (x[0], x[1]))
    out = defaultdict(list)
    last_t = {}
    cur_count = defaultdict(int)

    for k, t in events:
        if k not in last_t or t - last_t[k] > gap_ms:
            if k in last_t:
                out[k].append(cur_count[k])
            cur_count[k] = 0
        cur_count[k] += 1
        last_t[k] = t

    for k in list(last_t.keys()):
        out[k].append(cur_count[k])
    return out  # key -> list[count_per_session]


def bounded_final_per_key(activity_events, finished_keys, gap_ms):
    sessions = sessionize_counts(activity_events, gap_ms)
    per_key_max = {k: max(cnts) for k, cnts in sessions.items()}
    return {k: per_key_max[k] for k in per_key_max.keys() & finished_keys}


# --- Fixture with branches: finished vs unfinished and multiple sessions
activity = [
    ("A", 0), ("A", 1), ("A", 10_000),
    ("B", 0),
    ("C", 0), ("C", 1), ("C", 2),
]
finished = {"A", "C"}

res = bounded_final_per_key(activity, finished, gap_ms=5_000)
assert res == {"A": 2, "C": 3}, res
print("OK", res)
```

Runtime branch you must decide in real Flink jobs:

- **Branch A (bounded batch-style job):** you can rely on end-of-input to eventually advance watermarks (final watermark) so windows close. Prefer computing your final per-key values *without* co-process timers.
- **Branch B (must connect/join event-time streams):** only proceed if you can articulate the watermark behavior (single consistent watermark strategy, idleness detection for sparse streams) and can show that window results cannot arrive after you emit.

## Verification step (and corrective action on failure)

1. **Key-set check:** On a small fixture, verify that output keys equal `finished_keys ∩ keys_with_activity`.
   - If extra keys appear: tighten the output-eligibility predicate (don’t emit on “almost terminal” events).
   - If missing keys appear: remove timer-based gating; instead gate on deterministic completion (bounded end-of-input) or fix watermark/idleness so window operators can close.

2. **Value check:** For a few keys, hand-compute session groups and confirm the emitted max.
   - If values are too small / zeros: ensure the final statistic is computed *from window outputs*, not from a separate timer that may fire before the last window emits.

3. **Watermark sanity (if using event time in Flink):** print/log watermarks at critical operators in dev.
   - If watermarks stall: add idleness detection or unify sources/watermark strategy; otherwise switch to bounded computation that doesn’t depend on connected-stream watermark alignment.
