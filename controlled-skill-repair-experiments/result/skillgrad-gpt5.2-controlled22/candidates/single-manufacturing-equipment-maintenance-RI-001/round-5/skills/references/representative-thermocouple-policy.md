# Representative thermocouple policy (location-driven, not outcome-driven)

Use this chapter when the handbook gives thermocouple placement guidance (e.g., cold spot, largest/smallest mass, named positions) but your outputs require a single run-level thermocouple (`tc_id`) and metric value.

## Goal

Translate handbook language like “thermocouple the largest and smallest device” into an explicit, testable selection policy that maps `tc_location` → which sensor(s) are eligible to represent the run.

## Procedure

1. **Extract placement terms** from the handbook and map them to allowed `tc_location` labels in the dataset.
2. Build a `location_priority` list ordered from most to least representative.
3. Apply the policy consistently for each metric (ramp/TAL/peak). Do **not** switch between max/min across all thermocouples unless the handbook explicitly says “worst case across all sensors.”
4. Define a **fallback** only when the intended locations are missing in a run.

## Runnable example

```python
from collections import defaultdict

# Example inputs (replace with real df-derived rows)
rows = [
    {"run_id": "R1", "tc_id": "1", "tc_location": "largest_mass", "value": 1.2},
    {"run_id": "R1", "tc_id": "2", "tc_location": "smallest_mass", "value": 1.8},
    {"run_id": "R1", "tc_id": "3", "tc_location": "ambient", "value": 0.9},
]

cfg = {
    "representative_tc_policy": {
        "metric": {
            "mode": "named_location",
            "location_priority": ["largest_mass", "smallest_mass"],
            "fallback": "any",   # or "worst_case"
        }
    }
}

def pick_representative(rows_one_run, policy):
    mode = policy["mode"]
    if mode == "named_location":
        for loc in policy.get("location_priority", []):
            cand = [r for r in rows_one_run if r.get("tc_location") == loc and r.get("value") is not None]
            if cand:
                return sorted(cand, key=lambda r: (r["tc_id"]))[0]
        # fallback branch
        if policy.get("fallback") == "worst_case":
            cand = [r for r in rows_one_run if r.get("value") is not None]
            return sorted(cand, key=lambda r: (-r["value"], r["tc_id"]))[0] if cand else None
        if policy.get("fallback") == "any":
            cand = [r for r in rows_one_run if r.get("value") is not None]
            return sorted(cand, key=lambda r: (r["tc_id"]))[0] if cand else None
        return None
    elif mode == "worst_case":
        cand = [r for r in rows_one_run if r.get("value") is not None]
        return sorted(cand, key=lambda r: (-r["value"], r["tc_id"]))[0] if cand else None
    else:
        raise ValueError(f"unknown mode: {mode}")

picked = pick_representative(rows, cfg["representative_tc_policy"]["metric"])
print(picked)
```

## Runtime branches you must implement

- **Branch A (intended locations exist):** pick the first matching location in `location_priority`, tie-break by smallest `tc_id`.
- **Branch B (intended locations missing):** apply `fallback` (either pick any deterministic TC, or pick worst-case if the handbook explicitly allows it).

## Verification (with corrective action)

After computing outputs for a sample of runs:

1. **Verify selection uses location policy:** for each sampled run, assert the chosen `tc_id` is from the highest-priority available `tc_location`.
2. If the assertion fails:
   - print the run’s available `(tc_id, tc_location)` pairs,
   - update `location_priority` to match the handbook’s wording *and* the dataset’s labels,
   - re-run the metric computation before writing final JSONs.

```python

def verify_location_policy(run_rows, picked, location_priority):
    if picked is None:
        return True
    available_locs = {r.get("tc_location") for r in run_rows}
    expected = None
    for loc in location_priority:
        if loc in available_locs:
            expected = loc
            break
    if expected is None:
        return True  # nothing to verify; all intended locations absent
    assert picked.get("tc_location") == expected, (
        f"picked tc_location={picked.get('tc_location')} but expected={expected}"
    )
    return True

verify_location_policy(rows, picked, ["largest_mass", "smallest_mass"])
```
