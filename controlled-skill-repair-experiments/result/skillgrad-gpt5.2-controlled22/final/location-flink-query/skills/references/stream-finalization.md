# Stream finalization when output depends on completion

Use this when a task says (explicitly or implicitly) “emit one final result per key after completion” and your pipeline has a **primary event stream** (the data you aggregate) plus an **independent control/lifecycle stream** (the completion signal).

## Why naive solutions fail

When you `connect()` two bounded sources (e.g., two files), their **arrival order is not guaranteed** to match event-time order. If you emit on the *arrival* of a terminal event (FINISH/KILL/FAIL), you can finalize before many earlier primary events arrive, producing near-zero aggregates.

## Procedure (branched)

### Step 0 — Decide the expected output domain

Answer: should output include
- **A: all keys with any primary activity** (common in sharded/bounded tests), or
- **B: only keys with an explicit terminal/control record**?

If you cannot infer it, prefer **A** (compute from the primary stream; flush at end-of-input) unless the statement clearly restricts output to terminal-marked entities.

### Branch A — Output domain A (no terminal join required)

Compute the metric purely from the primary stream using event-time windows (e.g., session windows) or keyed state; emit via window completion or bounded end-of-input semantics.

### Branch B — Output domain B (terminal gates eligibility)

Use the terminal stream to decide *eligibility*, but make correctness come from event time:
1. Assign timestamps + watermarks to **both** streams.
2. On terminal event: store `terminal_ts` in keyed state; **do not emit yet**.
3. Register an **event-time** timer at `terminal_ts + allowed_lateness`.
4. Continue ingesting primary events and update aggregates for events with `event_ts <= terminal_ts`.
5. On timer: emit exactly once and clear state.

Decision rule: If you can’t put watermarks on both streams (or can’t rely on them), convert to a single stream (union + tag) and ensure event-time ordering per key via windows or buffering.

## Runnable Python sketch (simulates the bug + the fix)

```python
from dataclasses import dataclass
from typing import List, Dict, Tuple

@dataclass(frozen=True)
class Ev:
    key: str
    kind: str          # "primary" or "terminal"
    ts: int            # event-time integer
    value: int = 1     # used for primary aggregation


def naive_emit_on_terminal(arrival: List[Ev]) -> Dict[str, int]:
    agg: Dict[str, int] = {}
    finished: Dict[str, bool] = {}
    out: Dict[str, int] = {}

    for ev in arrival:
        if ev.kind == "primary" and not finished.get(ev.key, False):
            agg[ev.key] = agg.get(ev.key, 0) + ev.value
        if ev.kind == "terminal":
            finished[ev.key] = True
            out[ev.key] = agg.get(ev.key, 0)

    return out


def event_time_gated(arrival: List[Ev], allowed_lateness: int) -> Dict[str, int]:
    agg: Dict[str, int] = {}
    terminal_ts: Dict[str, int] = {}
    emitted: Dict[str, bool] = {}
    out: Dict[str, int] = {}

    # A simple "watermark": max event time observed so far (good enough for this toy).
    wm = -10**18

    def try_emit(key: str):
        if key in terminal_ts and not emitted.get(key, False):
            if wm >= terminal_ts[key] + allowed_lateness:
                out[key] = agg.get(key, 0)
                emitted[key] = True

    for ev in arrival:
        wm = max(wm, ev.ts)

        if ev.kind == "primary":
            # Only count primary events up to terminal time (once known)
            tts = terminal_ts.get(ev.key)
            if tts is None or ev.ts <= tts:
                agg[ev.key] = agg.get(ev.key, 0) + ev.value

        else:  # terminal
            terminal_ts[ev.key] = ev.ts

        try_emit(ev.key)

    # End-of-input: advance watermark to infinity to flush pending keys.
    wm = 10**18
    for k in list(terminal_ts.keys()):
        try_emit(k)

    return out


# --- Demo ---
arrival = [
    Ev("A", "terminal", 100),
    Ev("A", "primary", 10),
    Ev("A", "primary", 20),
]

naive = naive_emit_on_terminal(arrival)
fixed = event_time_gated(arrival, allowed_lateness=0)

print("naive:", naive)  # wrong: {'A': 0}
print("fixed:", fixed)  # correct: {'A': 2}
```

## Verification step (with corrective action)

Before you finalize your solution:
1. **Sample keys** (a few `jobId`s / entities) and compute:
   - `max_primary_ts` for that key
   - `terminal_ts` for that key (if any)
2. Verify your logic guarantees: you do **not** emit for a key until you can be confident no primary events with `ts <= terminal_ts` remain.

If this check fails (e.g., you find keys where `max_primary_ts` > `terminal_ts` but your code emits on terminal arrival):
- Switch to **Branch A** (drop the join; compute from primary + end-of-input flush), **or**
- Implement **Branch B** gating (event-time timestamps + watermarks + timer at `terminal_ts + allowed_lateness`), then re-run the sample check.
