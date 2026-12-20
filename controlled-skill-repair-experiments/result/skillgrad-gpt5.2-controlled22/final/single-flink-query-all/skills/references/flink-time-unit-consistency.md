# Flink event-time unit consistency (timestamps, gaps, timers)

Use this when you are working with Flink event time and **any** of these are true:
- the input timestamp field is in microseconds/nanoseconds, or
- you manually scale a session gap / watermark lag / allowed lateness / timer delay, or
- you move from one timestamp extractor to another.

The goal is to prevent “silent” mis-windowing where the job runs but window boundaries are wrong.

## Checklist + branched procedure

### 1) Choose the canonical unit

- Prefer **milliseconds** for event time when you use Flink `Time.*`, `Duration`, and built-in windows.
- If you truly must keep microseconds/nanoseconds, document exactly where you convert durations.

### 2) Enumerate all time-touching points (make a 2-column table)

**Timestamp sources** (value is an absolute event time):
- timestamp assigners / extractors
- event-time fields in parsed records

**Duration uses** (value is a relative time):
- session gap / tumbling size / sliding size
- watermark out-of-orderness
- allowed lateness
- event-time timers (`registerEventTimeTimer`)

### 3) Branch: decide your normalization strategy

#### Branch A — Normalize timestamps to milliseconds (recommended)

```python
def to_ms(ts: int, unit: str) -> int:
    if unit == "ms":
        return ts
    if unit == "us":
        return ts // 1000
    if unit == "ns":
        return ts // 1_000_000
    raise ValueError(f"unsupported unit: {unit}")

# Example: compute a session gap duration without manual scaling mistakes.
def gap_to_time(gap_seconds: int) -> int:
    return gap_seconds * 1000  # milliseconds
```

Then:
- use `Time.seconds(gap_seconds)` / `Time.minutes(m)` when possible,
- only use `Time.milliseconds(x)` when `x` is **provably milliseconds**.

#### Branch B — Keep timestamps in microseconds/nanoseconds (only if required)

```python
def duration_ms_from_us(duration_us: int) -> int:
    # Flink Time.* expects ms; convert explicitly.
    return duration_us // 1000

def duration_ms_from_ns(duration_ns: int) -> int:
    return duration_ns // 1_000_000

# Guardrail: reject values that would truncate unexpectedly.
def assert_multiple(duration: int, base: int, what: str) -> None:
    if duration % base != 0:
        raise ValueError(f"{what}={duration} not a multiple of {base}")
```

Then:
- keep **absolute** timestamps in the higher-resolution unit,
- convert **every duration** passed to Flink `Time.*` into milliseconds at the call site,
- add truncation guards when converting (so you notice unit drift early).

## Sanity check (quick numeric smell test)

Pick one human-scale constant (e.g., a 10-minute gap) and compute it in each unit:
- 10 min = 600 seconds
- = 600_000 ms
- = 600_000_000 us

Then confirm the value you pass to a Flink duration API matches the API’s unit.

## Verification step (must pass before you trust results)

1) Run a tiny fixture through the windowing logic (in unit tests or local run) where you know the intended boundaries.
2) Verify two expected, separate sessions/windows stay separate.

If verification fails:
- first re-check the *unit contract* at every duration call site (`Time.*`, `Duration.of*`, timer registration),
- then re-check timestamp normalization (integer division, truncation, wrong field),
- only after that, investigate watermark strategy / allowed lateness.
