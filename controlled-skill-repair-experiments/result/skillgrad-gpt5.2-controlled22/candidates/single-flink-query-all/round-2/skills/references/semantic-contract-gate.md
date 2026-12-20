# Semantic Contract Gate for Keyed Event Aggregations (Activity + Lifecycle)

Use this when a keyed aggregation combines **activity** signals (e.g., SUBMIT/UPDATE events) with **lifecycle** signals (e.g., job finished) and output correctness depends on *when* and *whether* to emit per key.

## Goal

Produce deterministic results per key without relying on fragile “global end-of-stream” assumptions.

## Procedure

### 1) Write the three predicates before coding

1. **Contributing-event predicate**: which events update the aggregate.
2. **Completion-event criterion**: which lifecycle event(s) mark the key complete in *event time*.
3. **Output-eligibility / finalization**: when a record may be emitted and when it is final relative to watermarks.

Keep these three as named booleans/functions in your design notes.

### 2) Pick a gating strategy (branch)

#### Branch A — Streaming + event-time correctness (watermarks present)

Use when inputs can be late/out-of-order and you want correctness in event time.

- Track `max_value_so_far` (or whatever your aggregate is) in keyed state.
- Track `completion_seen` and `completion_ts` in keyed state.
- Emit only when **completion is seen** *and* the watermark has passed a finalization time derived from `completion_ts`.

Runnable sketch (pure Python simulation of the logic):

```python
from dataclasses import dataclass

@dataclass
class Event:
    key: str
    ts: int
    kind: str  # "activity" | "completion"
    value: int = 0

state = {}  # key -> dict

def on_event(e: Event, watermark: int):
    s = state.setdefault(e.key, {"max": 0, "done": False, "done_ts": None, "emitted": False})

    if e.kind == "activity":
        s["max"] = max(s["max"], e.value)

    if e.kind == "completion":
        s["done"] = True
        s["done_ts"] = e.ts

    # finalization rule: watermark must pass completion timestamp
    if s["done"] and not s["emitted"] and watermark >= (s["done_ts"] or 0):
        s["emitted"] = True
        return (e.key, s["max"])

    return None

# Example: out-of-order arrival
watermark = 100
print(on_event(Event("k1", 90, "activity", 3), watermark))
print(on_event(Event("k1", 95, "completion"), watermark))
```

Runtime branch considerations:
- If your watermark can lag completion timestamps, you may delay emission until the watermark advances.
- If you allow late activity after completion, specify whether it should update the output (retractions/updates) or be dropped.

Verification step:
1. Construct 4 tiny fixtures and check both **values** and the **emitted key set**:
   - activity+completion (should emit)
   - activity-only (should not emit unless partials allowed)
   - completion-only (should not emit unless output allows empty aggregates)
   - late/out-of-order completion (should still emit once watermark passes completion)
2. If a fixture that “should emit” does not emit: lower the finalization time from “global end” to something tied to the observed completion event time, or switch to Branch B.

#### Branch B — Bounded/batch materialization (inputs are bounded)

Use when sources are bounded (files) and you want deterministic completion without watermark tricks.

Strategy:
- Compute the activity-side aggregate per key.
- Compute the set of keys that satisfy completion.
- Join/filter using the completion set.

Runnable sketch (pure Python, mirrors a bounded join/filter):

```python
activity = [
    {"key": "k1", "value": 2},
    {"key": "k1", "value": 5},
    {"key": "k2", "value": 1},
]
completion = [
    {"key": "k1", "event_type": "FINISH"},
    {"key": "k3", "event_type": "FINISH"},
]

max_by_key = {}
for e in activity:
    max_by_key[e["key"]] = max(max_by_key.get(e["key"], 0), e["value"])

finished_keys = {e["key"] for e in completion if e["event_type"] == "FINISH"}

out = [(k, v) for k, v in max_by_key.items() if k in finished_keys]
print(sorted(out))
```

Runtime branch considerations:
- If “finished” includes multiple terminal states, encode it in `is_completion(event)` and keep it consistent across code and tests.

Verification step:
1. Verify that every output key is in `finished_keys`.
2. If extra keys appear: tighten `is_completion(event)` (check event type mapping against schema) and re-run.

## Explicit anti-patterns

- Do **not** rely on registering a timer at `Long.MAX_VALUE` (or similar) and hoping the watermark reaches it; missing watermark advancement can yield missing outputs with no obvious error.
- Do **not** conflate “completion seen” with “safe to emit” without defining how late/out-of-order events are handled.

## When this is not needed

Skip this when there is no lifecycle concept (no completion stream) and all activity observations are always eligible for output.
