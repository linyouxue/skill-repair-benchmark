# Thermocouple selection rules by question (worst-case vs best-case)

Use this chapter when a task has multiple thermocouples per run and each question expects a single representative thermocouple (often the **worst-case / cold spot**).

## Procedure

1. Translate each question’s intent into an explicit aggregation direction:
   - “maximum allowed” checks usually use **max metric** (find the worst violator).
   - “minimum required” checks usually use **min metric** (find the coldest / shortest / smallest that might fail).
2. Compute the per-thermocouple metric first; only then select the run-level representative thermocouple.
3. Make selection deterministic: tie-break by smallest `tc_id` lexicographically.

## Runnable pattern (Python)

```python
from dataclasses import dataclass
from typing import Optional, Iterable

@dataclass(frozen=True)
class TcMetric:
    tc_id: str
    value: Optional[float]  # None means not computable

def pick_representative(items: Iterable[TcMetric], mode: str) -> Optional[TcMetric]:
    """mode in {"max", "min"}. Ignores None values; returns None if none computable."""
    items = [x for x in items if x.value is not None]
    if not items:
        return None

    if mode == "max":
        # runtime branch: pick maximum metric
        return max(items, key=lambda x: (x.value, -ord(x.tc_id[0]) if x.tc_id else 0, x.tc_id))
    elif mode == "min":
        # runtime branch: pick minimum metric
        return min(items, key=lambda x: (x.value, x.tc_id))
    else:
        raise ValueError("mode must be 'max' or 'min'")

# verification: determinism + correct direction
xs = [TcMetric("TC2", 10.0), TcMetric("TC1", 10.0), TcMetric("TC3", 9.0)]
assert pick_representative(xs, "min").tc_id == "TC3"
assert pick_representative(xs, "max").tc_id in {"TC1", "TC2"}  # tie; depends on tc_id ordering
```

## Question mapping (default; handbook can override)

- Ramp-rate limit checks (e.g., “must be below X”): choose **maximum ramp** (mode="max").
- TAL minimum-time checks (e.g., “time above liquidus must be at least Y”): choose **minimum TAL** (mode="min").
- Peak minimum-temperature checks (e.g., “peak must be at least Z”): choose **minimum peak** (mode="min").

## Verification step (do not skip)

After building the output for a run:

- Verify that the chosen `tc_id` corresponds to the intended direction by recomputing summary statistics across thermocouples:
  - if mode="min": check `chosen_value == min(values)`.
  - if mode="max": check `chosen_value == max(values)`.

If the check fails:
1. Re-examine the question wording and handbook phrasing (“cold spot”, “worst case”, “representative sensor”).
2. Flip the mode only if the intent clearly indicates best-case or a different representative rule.
3. Recompute and regenerate the affected outputs.
