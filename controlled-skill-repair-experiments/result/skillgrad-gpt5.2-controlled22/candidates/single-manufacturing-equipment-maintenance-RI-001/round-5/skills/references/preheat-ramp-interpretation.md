# Preheat ramp interpretation: region disambiguation + boundary interpolation

Use this when the handbook describes “preheat” as a *section/zone goal* (often “generally between X–Y °C”) but the task asks for “max ramp during preheat”, or when the preheat region is specified as a temperature band and your sampled data can cross band edges.

## 1) Disambiguate the preheat region definition

Pick one of these region models, based on evaluator-visible handbook language:

- **Time window**: handbook provides start/end times (rare).
- **Zone/section window**: handbook defines “preheat section” as a set of zones/segments (common in oven discussions).
- **Temperature band**: handbook explicitly defines the metric “between X and Y °C” (sometimes used as a proxy).

Runtime branch (choose one):

```python
from dataclasses import dataclass
from typing import Optional, Literal, Dict, Any

RegionType = Literal["time_band", "zone_band", "temp_band"]

@dataclass
class Region:
    type: RegionType
    params: Dict[str, Any]

def choose_region(handbook_signals: Dict[str, bool], extracted_numbers: Dict[str, Optional[float]]) -> Region:
    if handbook_signals.get("explicit_time_window"):
        return Region("time_band", {"t_start_s": extracted_numbers["t_start_s"], "t_end_s": extracted_numbers["t_end_s"]})
    if handbook_signals.get("explicit_zone_section"):
        return Region("zone_band", {"zones": extracted_numbers.get("zones", [])})
    return Region("temp_band", {"tmin": extracted_numbers["tmin"], "tmax": extracted_numbers["tmax"]})
```

Verification step: print the chosen `Region` and the handbook evidence string(s) you used.
- If you cannot point to explicit handbook language for the chosen model, mark the ambiguity and proceed with a documented conservative policy (below).

## 2) Compute max ramp in a temperature band without dropping boundary crossings

If you use a temperature band `[tmin, tmax]`, do **not** require both endpoints of a sampled segment to lie inside the band. Instead, compute the slope over the *portion of the segment inside the band* using linear interpolation in time.

### Algorithm (segment clipping)
For each adjacent segment `(t0, y0) -> (t1, y1)` with `t1 > t0`:
1. If `y0 == y1`: slope is 0; it contributes only if the flat segment overlaps the band.
2. Solve for the times where the segment crosses `tmin` and `tmax` (if it does).
3. Clip the segment to the overlap interval `[ta, tb]` where the interpolated temperature stays within the band.
4. The slope over any sub-interval of a linear segment is constant: `(y1 - y0)/(t1 - t0)`.
5. If the clipped overlap has positive duration, consider that slope for the max.

Runnable code:

```python
import numpy as np

def _crossing_time(t0, y0, t1, y1, y_target):
    # Returns time where linear segment hits y_target, or None if parallel.
    if y1 == y0:
        return None
    frac = (y_target - y0) / (y1 - y0)
    return t0 + frac * (t1 - t0)

def max_slope_in_temp_band_interpolated(df_one_tc, tmin, tmax):
    g = df_one_tc.sort_values("time_s")
    t = g["time_s"].to_numpy(float)
    y = g["temp_c"].to_numpy(float)

    best = None
    for i in range(1, len(g)):
        t0, t1 = t[i-1], t[i]
        y0, y1 = y[i-1], y[i]
        if t1 <= t0:
            continue

        s = (y1 - y0) / (t1 - t0)

        # Find overlap in time where temperature is within [tmin, tmax]
        candidates = [t0, t1]
        for thr in (tmin, tmax):
            tc = _crossing_time(t0, y0, t1, y1, thr)
            if tc is not None:
                candidates.append(tc)

        # Evaluate each sub-interval induced by crossings
        candidates = sorted(candidates)
        for a, b in zip(candidates[:-1], candidates[1:]):
            if b <= a:
                continue
            mid = (a + b) / 2.0
            # mid-point temperature by interpolation
            if y1 == y0:
                ymid = y0
            else:
                frac = (mid - t0) / (t1 - t0)
                ymid = y0 + frac * (y1 - y0)
            if tmin <= ymid <= tmax:
                best = s if best is None else max(best, s)
                break  # slope constant for this segment; no need to check other sub-intervals

    return best
```

Runtime branch (when interpolation is unnecessary):
- If all segments are already fully inside the band (both endpoints inside), you may use the simpler endpoint-only filter.

```python
def max_slope_temp_band_endpoint_only(df_one_tc, tmin, tmax):
    g = df_one_tc.sort_values("time_s")
    t = g["time_s"].to_numpy(float)
    y = g["temp_c"].to_numpy(float)
    best = None
    for i in range(1, len(g)):
        dt = t[i] - t[i-1]
        if dt <= 0:
            continue
        if (tmin <= y[i-1] <= tmax) and (tmin <= y[i] <= tmax):
            s = (y[i] - y[i-1]) / dt
            best = s if best is None else max(best, s)
    return best
```

Verification step (required diagnostic): compare both methods on a few runs/TCs.

```python
def diagnostic_compare(df_one_tc, tmin, tmax):
    a = max_slope_temp_band_endpoint_only(df_one_tc, tmin, tmax)
    b = max_slope_in_temp_band_interpolated(df_one_tc, tmin, tmax)
    return a, b

# After computing a,b:
# - If b is None but a is not None: keep a.
# - If both are numbers and b > a by a noticeable margin, endpoint-only is underestimating.
```

Corrective action on failure:
- If the diagnostic shows `interpolated > endpoint_only` for any sampled run/TC, switch Q01 ramp computation to the interpolated method for *all* runs (to avoid biased violating-run selection).

## 3) Representative thermocouple policy: choose explicitly, keep deterministic

Handbooks often discuss thermocouple placement (“cold spot”, “largest mass”, etc.) without explicitly saying how to reduce multiple TCs for a specific metric.

Runtime branch:
- If the handbook explicitly names the representative sensor for ramp (e.g., a control TC location), select that TC.
- Otherwise, choose a policy and document it (if allowed by the task), e.g.:
  - **Conservative heating-rate risk**: select **maximum ramp** across TCs.
  - **Representative location**: select TC corresponding to “largest thermal mass” (requires mapping TC ids to placement metadata).

Runnable selection helper:

```python
def select_tc_by_policy(tc_metric_items, policy):
    # tc_metric_items: list of (tc_id, value)
    items = [(str(tc), v) for tc, v in tc_metric_items if v is not None]
    if not items:
        return None, None

    if policy == "max_metric":
        return sorted(items, key=lambda x: (-x[1], x[0]))[0]
    if policy == "min_metric":
        return sorted(items, key=lambda x: (x[1], x[0]))[0]
    # policy == "named_tc" expects a separate lookup; return None here to force explicit handling
    return None, None
```

Verification step:
- Confirm the chosen policy matches a quoted handbook sentence or an explicit task instruction.
- If not matchable, include a “policy_used” field in debug logs (not output unless allowed). If the task is strict and disallows extra fields, keep this only in your internal notes.

Corrective action on failure:
- If evaluation mismatch persists and handbook is ambiguous, rerun with the *alternate* plausible policy (max vs named vs representative placement) and re-check whether violating runs / tc_id outputs align.
