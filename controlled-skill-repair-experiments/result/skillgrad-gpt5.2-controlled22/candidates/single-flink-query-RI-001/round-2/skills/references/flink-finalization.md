---
description: Shard-aware Flink pattern for separating activity aggregation from lifecycle-defined key coverage, with bounded finalization and mandatory key-coverage verification.
---

# Shard-aware Flink finalization for lifecycle + activity streams

Use this when your inputs may be partial/sharded such that a lifecycle stream (job start/finish/fail/kill) and an activity stream (task submissions, events) are not jointly complete in the provided files.

## Goal

Produce an output where:

- Activity events contribute to an aggregate (e.g., max stage count, max session size).
- Lifecycle events define which keys must appear (e.g., every finished jobId must be present).
- Finalization is bounded (end-of-input / window close), not dependent on “seeing a finish” unless finish is guaranteed complete.

## Procedure (algorithm with runtime branches)

### Step 1: Decide the output key-set contract

Branch on the evaluator-visible requirement:

- **Branch A (lifecycle-defined keys):** Output must contain every key observed in lifecycle terminal events (often “for each finished/completed jobId”). Missing activity implies default value 0.
- **Branch B (activity-defined keys):** Output must contain only keys that had qualifying activity. Missing activity implies “no row”.

If unclear, assume Branch A and add a verification check (below) to detect missing keys.

### Step 2: Compute activity-derived aggregate (bounded finalization)

Prefer window/session aggregations that close by watermark / end-of-input, so results exist even when lifecycle events are missing.

### Step 3: Compute lifecycle key stream (e.g., finished jobs)

Filter lifecycle events to the terminal set and emit a single “finished” marker per key.

### Step 4: Join/CoProcess to ensure key coverage

- In **Branch A**, left-join finished keys with activity results, defaulting missing aggregates to 0.
- In **Branch B**, ignore lifecycle keys for eligibility; emit only for activity keys.

## Runnable reference implementation (Py, models the logic)

```python
from collections import defaultdict

def compute_activity_max(activity_events):
    # activity_events: iterable of dicts with keys: key, contributes(bool), value(int)
    max_by_key = {}
    for e in activity_events:
        if not e.get("contributes"):
            continue
        k = e["key"]
        v = int(e.get("value", 0))
        max_by_key[k] = max(v, max_by_key.get(k, 0))
    return max_by_key


def finished_keys(lifecycle_events, terminal_types):
    # lifecycle_events: iterable of dicts with keys: key, event_type
    return {e["key"] for e in lifecycle_events if e.get("event_type") in terminal_types}


def produce_output(activity_events, lifecycle_events, *, contract_requires_all_lifecycle_keys):
    terminal = {"FINISH", "FAIL", "KILL", "LOST"}
    act = compute_activity_max(activity_events)
    fin = finished_keys(lifecycle_events, terminal)

    if contract_requires_all_lifecycle_keys:
        # Branch A: lifecycle-defined key set
        return {k: int(act.get(k, 0)) for k in fin}
    else:
        # Branch B: activity-defined key set
        return dict(act)


# --- Example run ---
activity = [
    {"key": "A", "contributes": True, "value": 3},
    {"key": "A", "contributes": True, "value": 5},
    {"key": "B", "contributes": False, "value": 99},
]
life = [
    {"key": "A", "event_type": "FINISH"},
    {"key": "B", "event_type": "FINISH"},
]

out_a = produce_output(activity, life, contract_requires_all_lifecycle_keys=True)
out_b = produce_output(activity, life, contract_requires_all_lifecycle_keys=False)

assert out_a == {"A": 5, "B": 0}
assert out_b == {"A": 5}
print("ok")
```

## Verification (must-run) + corrective action

After you can produce output locally (or in a unit/integration test), run:

1. `finished_count = number of distinct finished keys observed`
2. `output_count = number of output rows`

### If Branch A (lifecycle-defined keys)

- **Expected:** `output_count == finished_count`.
- **If it fails:**
  1) Find missing keys by set-diff (`finishedKeys - outputKeys`).
  2) Confirm whether your logic mistakenly requires activity presence (e.g., `max != null && max > 0`) before emitting.
  3) Fix by left-joining finished keys with activity results and defaulting missing values to 0.

### If Branch B (activity-defined keys)

- **Expected:** `outputKeys` is a subset of `activityKeys` and contains no lifecycle-only keys.
- **If it fails:**
  1) Identify lifecycle-only keys in output (`outputKeys - activityKeys`).
  2) Fix by reinstating an explicit eligibility gate that is updated only on contributing activity.

## Notes for Flink DataStream implementations

- For bounded sources, you can rely on final watermarks/end-of-input to close windows and then emit window results.
- If you must connect streams, keep three predicates separate:
  - contributing activity (updates aggregates),
  - eligibility (which keys may emit),
  - finalization (when results are final).
