---
description: Prevent incorrect keyed event-time aggregations by making completion and emission predicates explicit and by validating timer and watermark behavior with small fixtures.
---

# Semantic Contract Gate for Keyed Event Aggregations (Activity + Lifecycle)

Use this when an aggregation mixes **activity events** (observations) with **lifecycle events** (completion/termination) and must emit only when results are final in **event time**.

## 1) Write the three predicates first

Define them as short boolean functions (or a table) before touching Flink code:

1. **Contributing-event predicate**: which events add observations to the aggregate.
2. **Completion predicate (event time)**: which lifecycle event(s) make a key complete, and how to treat missing / duplicate / late completion.
3. **Output-eligibility + finalization predicate**: when a key may be emitted and when it is final relative to watermarks.

### Runnable reference model (pure Python)

```python
from dataclasses import dataclass
from typing import Iterable, Optional

@dataclass
class Ev:
    key: str
    kind: str          # "activity" or "lifecycle"
    ts_ms: int
    subtype: str       # e.g. activity type, lifecycle terminal type


def is_contributing(e: Ev) -> bool:
    return e.kind == "activity"


def is_completion(e: Ev) -> bool:
    return e.kind == "lifecycle" and e.subtype in {"COMPLETED"}


def eligibility(has_activity: bool, completion_ts: Optional[int], watermark_ms: int, final_gap_ms: int) -> bool:
    if not has_activity:
        return False
    if completion_ts is None:
        return False
    return watermark_ms >= completion_ts + final_gap_ms
```

Decision rule: If you cannot state these predicates independently of Flink operators, you are not ready to implement.

## 2) Finalize per key using bounded event-time timers (never `Long.MAX_VALUE`)

**Correctness trigger:** tie emission to a **per-key bound** derived from the completion timestamp, not to “end of input”.

- When a completion event arrives for key `k` at time `t_complete`, register an event-time timer at `t_complete + final_gap`.
- Emit when that timer fires (or when `currentWatermark >= t_complete + final_gap`).

### Runnable timer simulation

```python
from typing import Dict, List


def simulate_finalize(events: List[Ev], final_gap_ms: int, watermark_ms: int):
    # state
    has_activity: Dict[str, bool] = {}
    completion_ts: Dict[str, int] = {}
    timers: Dict[str, int] = {}

    # ingest
    for e in sorted(events, key=lambda x: x.ts_ms):
        if is_contributing(e):
            has_activity[e.key] = True
        if is_completion(e):
            # choose earliest/first completion in event time (policy choice)
            completion_ts[e.key] = min(completion_ts.get(e.key, e.ts_ms), e.ts_ms)
            timers[e.key] = completion_ts[e.key] + final_gap_ms

    # fire timers that are <= watermark
    emitted = []
    for k, t in timers.items():
        if watermark_ms >= t and eligibility(has_activity.get(k, False), completion_ts.get(k), watermark_ms, final_gap_ms):
            emitted.append(k)
    return sorted(emitted)


events = [
    Ev("A", "activity", 1000, "X"),
    Ev("A", "lifecycle", 5000, "COMPLETED"),
    Ev("B", "lifecycle", 6000, "COMPLETED"),
]
print(simulate_finalize(events, final_gap_ms=1000, watermark_ms=7000))  # ['A']
```

Runtime branch:
- If completion arrives **before** the last contributing activity in event time, your `final_gap_ms` must cover that possible lag, or you must delay finalization another way (e.g., stage/session gap).

## 3) Watermarks: default to bounded out-of-orderness unless monotonicity is proven

### Branch: monotonic timestamps are *not* guaranteed
Use bounded out-of-orderness, with a delay chosen from observed disorder or a safe bound.

### Branch: monotonic timestamps are guaranteed
Only then use `forMonotonousTimestamps()`, and document the guarantee (per partition/per key) that makes it safe.

### Runnable check for “obviously non-monotonic” ordering

```python
def is_monotonic_non_decreasing(ts: Iterable[int]) -> bool:
    prev = None
    for t in ts:
        if prev is not None and t < prev:
            return False
        prev = t
    return True

print(is_monotonic_non_decreasing([1, 2, 2, 3]))
print(is_monotonic_non_decreasing([1, 3, 2]))
```

Verification step:
- If your input sample is not monotonic, switch to bounded out-of-orderness and re-run your fixtures. If it is monotonic, still verify the guarantee is structural (e.g., source ordering), not accidental for the sample.

## 4) Verify with fixtures that test both values and the emitted key set

Build 3–6 tiny fixtures and check:
- activity + completion ⇒ emitted
- activity only ⇒ not emitted (unless partials allowed)
- completion only ⇒ not emitted (unless defaults explicitly required)
- late/out-of-order completion ⇒ behavior matches predicate

### Runnable fixture harness

```python
def verify(expected_keys, events, final_gap_ms, watermark_ms):
    got = simulate_finalize(events, final_gap_ms=final_gap_ms, watermark_ms=watermark_ms)
    assert got == expected_keys, f"expected {expected_keys}, got {got}"

# Branch A: completion-only suppressed
verify([], [Ev("X", "lifecycle", 10, "COMPLETED")], final_gap_ms=0, watermark_ms=10)

# Branch B: activity+completion emitted after watermark passes completion+gap
verify([], [Ev("Y", "activity", 5, "A"), Ev("Y", "lifecycle", 10, "COMPLETED")], final_gap_ms=10, watermark_ms=15)
verify(["Y"], [Ev("Y", "activity", 5, "A"), Ev("Y", "lifecycle", 10, "COMPLETED")], final_gap_ms=10, watermark_ms=20)
```

Corrective action on failure:
- If extra keys appear: tighten the output-eligibility predicate (usually “require at least one qualifying activity”).
- If expected keys are missing: inspect whether the finalization time is reachable by watermark; reduce reliance on end-of-input triggers; register per-key timers at `completionTs + gap`.
