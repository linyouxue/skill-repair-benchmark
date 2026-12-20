# Flink finalization vs completion-event gating (bounded / partial inputs)

Use this when an aggregation mixes **contributing activity** (events that update state) with **lifecycle/completion** events (events that may be absent in the input slice), and the task text mentions “finished/complete” or similar.

## Procedure: choose the finalization signal without dropping valid keys

### 1) Classify signals you have

- **Contributing activity:** events that should make a key eligible and update aggregates.
- **Lifecycle/completion:** events like START/FINISH/END that may *not* be present for every key in a shard.
- **Bounded finality:** end-of-input, final watermark, or window/session closure that can finalize state even without lifecycle events.

### 2) Branch on completion-event completeness

```python
from collections import defaultdict

def completion_coverage(events, key_fn, is_completion_fn):
    seen_activity = set()
    seen_completion = set()
    for e in events:
        k = key_fn(e)
        if is_completion_fn(e):
            seen_completion.add(k)
        else:
            seen_activity.add(k)
    return {
        "activity_keys": seen_activity,
        "completion_keys": seen_completion,
        "missing_completion_for_activity": seen_activity - seen_completion,
    }

coverage = completion_coverage(
    events,
    key_fn=lambda e: e["key"],
    is_completion_fn=lambda e: e["type"] == "COMPLETED",
)

if coverage["missing_completion_for_activity"]:
    finalization_mode = "bounded_finalization"
else:
    finalization_mode = "completion_gated"
```

**Branch A — `bounded_finalization`:** completion events are not reliably present (common with sharded/time-sliced inputs).
- Do **not** require lifecycle/completion to emit.
- Finalize using window/session closure and emit at end-of-input / on final watermark.
- Still apply the **eligibility gate**: never emit for keys with no qualifying activity; never synthesize zero rows unless explicitly required.

**Branch B — `completion_gated`:** completion events are reliably present and are the contractual “done” signal.
- It is safe to finalize on completion events.
- Still apply the **eligibility gate**: completion events must not create an aggregate.

### 3) Implement with explicit separation: eligibility vs finalization

```python
from collections import defaultdict

eligible = defaultdict(bool)
agg = defaultdict(int)

def on_activity(key, value):
    agg[key] += value
    eligible[key] = True

def maybe_emit(key):
    if not eligible[key]:
        return None
    return (key, agg[key])

outputs = []

if finalization_mode == "completion_gated":
    for e in events:
        k = e["key"]
        if e["type"] == "ACTIVITY":
            on_activity(k, e["value"])
        elif e["type"] == "COMPLETED":
            row = maybe_emit(k)
            if row is not None:
                outputs.append(row)
else:
    # Bounded finalization: emit after processing the bounded input.
    for e in events:
        if e["type"] == "ACTIVITY":
            on_activity(e["key"], e["value"])

    for k in list(agg.keys()):
        row = maybe_emit(k)
        if row is not None:
            outputs.append(row)
```

### 4) Verification (must include “key set”)

Check both values and **which keys appear**.

```python
expected_keys = set(expected_output_keys)
actual_keys = {k for (k, _) in outputs}

if expected_keys != actual_keys:
    missing = expected_keys - actual_keys
    extra = actual_keys - expected_keys
    raise AssertionError(
        f"Key-set mismatch. missing={sorted(missing)[:10]} extra={sorted(extra)[:10]}"
    )
```

**If verification fails:**
- If keys are **missing**, re-check that you did not accidentally gate emission on lifecycle/completion in a dataset where completion is partial; switch to bounded finalization and re-run.
- If keys are **extra**, re-check the eligibility predicate; ensure only qualifying activity sets `eligible[key] = True`, and ensure lifecycle-only keys cannot pass the gate.
