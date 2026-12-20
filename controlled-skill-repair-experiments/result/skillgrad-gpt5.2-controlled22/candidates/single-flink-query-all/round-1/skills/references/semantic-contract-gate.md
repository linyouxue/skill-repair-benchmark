# Semantic Contract Gate for Keyed Event Aggregations (activity + lifecycle)

Use this when a keyed aggregation mixes two semantic roles of events:
- **Activity events**: contribute observations to per-key state (e.g., stages, counters).
- **Lifecycle events**: signal a key is *complete* (e.g., job finished, session ended).

Goal: make correctness decidable *before* you code by writing three predicates and testing them with tiny fixtures.

## Procedure: define the three predicates

Write these down as explicit boolean functions over a single event (and, where needed, over the key’s state):

1. **Contributing-event predicate** `is_contributing(e)`
   - Which event types update state?
   - Which fields are used (and what to do if missing)?

2. **Completion-event criterion** `is_completion(e)`
   - Which lifecycle event(s) mark the key complete?
   - Is completion defined in **event time** or processing time?
   - What is the rule for **late/out-of-order** completion events?
   - What is the rule for **missing** completion events?

3. **Output-eligibility criterion** `is_eligible(state, watermark)`
   - Do you emit only after completion, or allow partials?
   - When is the output **final** (e.g., completion observed AND watermark past completion time)?
   - If completion never arrives, do you drop, time out, or emit “best-effort”?

Decision rule:
- If you cannot answer (2) and (3) precisely, you do not yet have acceptance criteria; stop and clarify requirements.

## Reference implementation sketch (Python)

This is not Flink code; it’s a runnable sketch you can use to sanity-check semantics.

```python
from dataclasses import dataclass
from typing import Iterable, Optional, Dict, Any

@dataclass
class Event:
    key: str
    event_type: str
    event_time: int  # e.g., epoch millis
    payload: Dict[str, Any]

@dataclass
class KeyState:
    contributions: int = 0
    completed_at: Optional[int] = None

def is_contributing(e: Event) -> bool:
    return e.event_type in {"activity"}

def is_completion(e: Event) -> bool:
    return e.event_type in {"completed"}

def update_state(state: KeyState, e: Event) -> KeyState:
    if is_contributing(e):
        state.contributions += 1
    if is_completion(e):
        # Branch: multiple completion events — keep the earliest or latest by policy
        state.completed_at = min(state.completed_at, e.event_time) if state.completed_at is not None else e.event_time
    return state

def is_eligible(state: KeyState, watermark: int) -> bool:
    # Branch A: emit only once completion is known and considered final
    if state.completed_at is None:
        return False
    return watermark >= state.completed_at

def run(events: Iterable[Event], watermark: int) -> Dict[str, KeyState]:
    by_key: Dict[str, KeyState] = {}
    for e in events:
        st = by_key.setdefault(e.key, KeyState())
        by_key[e.key] = update_state(st, e)
    return by_key
```

## Runtime branches you must decide (and document)

### Branch 1 — Completion arrives late/out-of-order
- **If completion is event-time based**: state may become eligible only once `watermark >= completed_at`.
- **If completion is processing-time based**: late completion can incorrectly “finalize” too early; avoid unless required.

### Branch 2 — Activity exists but completion never arrives
Pick one:
- Drop (never emit for that key).
- Timeout policy (emit after inactivity or max age) — then *that timeout becomes your completion-event criterion*.
- Emit partials continuously — then output-eligibility is “always true,” and you must redefine what “correct” means.

### Branch 3 — Completion exists but no qualifying activity
Typically do **not** emit the key; encode this in `is_eligible` or in the final projection.

## Verification: fixtures that catch semantic gaps

Construct tiny event lists and assert both:
1) **Emitted key set** matches expectation.
2) **Aggregate values** match expectation.

Runnable example fixtures:

```python
def emitted_keys(states: Dict[str, KeyState], watermark: int) -> set[str]:
    return {k for k, st in states.items() if is_eligible(st, watermark)}

def test_fixtures():
    wm = 100

    # Fixture 1: activity + completion => emitted
    states = run([
        Event("A", "activity", 10, {}),
        Event("A", "completed", 20, {}),
    ], watermark=wm)
    assert emitted_keys(states, wm) == {"A"}
    assert states["A"].contributions == 1

    # Fixture 2: activity only => not emitted
    states = run([Event("B", "activity", 10, {})], watermark=wm)
    assert emitted_keys(states, wm) == set()

    # Fixture 3: completion only => not emitted (unless you explicitly allow it)
    states = run([Event("C", "completed", 20, {})], watermark=wm)
    assert emitted_keys(states, wm) == {"C"} if is_eligible(states["C"], wm) and states["C"].contributions > 0 else set()

    # Fixture 4: late completion with watermark behind => not final yet
    states = run([
        Event("D", "activity", 10, {}),
        Event("D", "completed", 200, {}),
    ], watermark=150)
    assert "D" not in emitted_keys(states, 150)

if __name__ == "__main__":
    test_fixtures()
    print("ok")
```

Corrective action on failure:
- If a fixture fails because extra keys are emitted: tighten `is_eligible` (and/or require `contributions > 0`).
- If a fixture fails because expected keys are missing: revisit `is_completion` and the watermark/finality rule.
- If aggregates are wrong but key set is right: revisit `is_contributing` and how state updates handle duplicates/resubmits.
