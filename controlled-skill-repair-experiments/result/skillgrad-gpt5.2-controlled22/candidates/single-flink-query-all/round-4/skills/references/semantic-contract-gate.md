# Semantic Contract Gate for Keyed Event Aggregations (Flink)

Use this when a keyed aggregation mixes **activity signals** (events that contribute measurements) with **lifecycle signals** (events that indicate a key is “done”) and the output must be correct under **event time**.

## 1) Write the three predicates (before coding)

Define, in plain language, three separate predicates:

1. **Contributing-event predicate**: which events add observations (e.g., only activity type X, only status=Y).
2. **Completion-event criterion**: which lifecycle events mark the key complete in *event time* (and what to do with missing/late/out-of-order completion).
3. **Output-eligibility / finalization predicate**: when the key is allowed to be emitted and whether the emitted record is final (often: completion observed **and** watermark passed completion time **and** at least one qualifying activity observed).

If (3) is not explicit, implementations commonly leak extra keys by defaulting “missing activity” to 0.

## 2) Implementation sketch with explicit eligibility gating

Runnable Python sketch that mirrors the logic you’ll implement in Flink (state + finalize on timer).

```python
from dataclasses import dataclass
from typing import Optional

@dataclass
class State:
    max_value: Optional[int] = None
    saw_activity: bool = False
    completion_ts: Optional[int] = None


def on_activity(state: State, value: int) -> None:
    state.saw_activity = True
    state.max_value = value if state.max_value is None else max(state.max_value, value)


def on_completion(state: State, event_time_ms: int) -> None:
    state.completion_ts = event_time_ms


def on_timer(state: State) -> Optional[int]:
    # Branch A: completion observed but no qualifying activity -> suppress emission
    if state.completion_ts is not None and not state.saw_activity:
        return None

    # Branch B: completion observed and activity observed -> emit aggregate
    if state.completion_ts is not None and state.saw_activity:
        return state.max_value

    # Branch C: no completion -> not final; emit nothing
    return None
```

Decision rule: **Default to emitting nothing unless the task explicitly asks for default values** (e.g., “emit 0 for missing”).

## 3) Micro-fixtures: verify both values and emitted key set

Create tiny, hand-checkable fixtures and validate:

```python
def run_fixture(activity_values, completion_ts) -> Optional[int]:
    s = State()
    for v in activity_values:
        on_activity(s, v)
    if completion_ts is not None:
        on_completion(s, completion_ts)
    return on_timer(s)

# Fixture 1: activity + completion -> must emit
assert run_fixture([1, 3, 2], 1000) == 3

# Fixture 2: activity but no completion -> must NOT emit (unless partials allowed)
assert run_fixture([2], None) is None

# Fixture 3: completion but no activity -> must NOT emit
assert run_fixture([], 1000) is None
```

### Verification step (with corrective action)

- If a “completion-only” key emits (e.g., `0`), **tighten output eligibility**: add `saw_activity` (or `max_value is not None`) gating to the finalize path.
- If an “activity-only” key emits, **tighten completion semantics**: require completion + watermark finalization (or change output mode to allow partials explicitly).
- If expected keys are missing, **check finalization trigger**: ensure you don’t rely on global/end-of-stream timers; schedule per-key finalize timers derived from completion time and session/window bounds.
