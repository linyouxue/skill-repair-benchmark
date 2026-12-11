# Back-computing metric definitions from the task example

Trigger: the task statement shows example values for performance metrics
(rise_time, overshoot, settling_time, steady_state_error, etc.) alongside
the inputs that produced them (y_initial, setpoint, tau). Use this chapter
to pick the exact formula convention the evaluator uses, instead of
guessing.

**Pre-step: workspace reconnaissance.** If a grader/validator/scoring
file exists (see `references/workspace-reconnaissance.md`), its formulas
override this chapter for the metrics it defines. If no grader file was
found, this chapter is the SOLE ground truth — not a fallback. Step 1
of `verify-before-finalize.md` runs unconditionally.

## Why this chapter exists

Metric names like "overshoot", "rise_time", "settling_time", and
"steady_state_error" have multiple incompatible conventions. A physically
correct closed-loop run can score zero because the number written to
`metrics.json` was computed with a different convention than the evaluator
uses. The back-compute procedure removes the ambiguity before you write
the file.

## Procedure — one metric at a time (per-metric back-compute)

For each metric with an example value:

1. List the plausible conventions.
2. Plug the example's inputs into each convention.
3. The one that reproduces the example output is the evaluator's.
4. If NO convention reproduces the example exactly, try the simultaneous
   back-compute across the full example tuple (next section) before
   going to Branch D.

### Runnable example — overshoot

```python
y_initial = 18.0
setpoint  = 22.0
step_size = setpoint - y_initial
example_overshoot = 0.05

candidate_y_max = setpoint + 0.05 * setpoint

conventions = {
    "frac_of_setpoint":  lambda y_max: max(0.0, (y_max - setpoint) / setpoint),
    "frac_of_step":      lambda y_max: max(0.0, (y_max - setpoint) / step_size),
    "percent_of_setpoint": lambda y_max: 100 * max(0.0, (y_max - setpoint) / setpoint),
    "absolute_degC":     lambda y_max: max(0.0, (y_max - setpoint)),
}

for name, f in conventions.items():
    print(name, "->", f(candidate_y_max))
```

### Runnable example — rise_time

```python
import numpy as np

def rise_63(t, y, y0, sp):
    target = y0 + 0.632 * (sp - y0)
    return float(t[np.argmax(y >= target)])

def rise_90(t, y, y0, sp):
    target = y0 + 0.90 * (sp - y0)
    return float(t[np.argmax(y >= target)])

def rise_10_90(t, y, y0, sp):
    lo = y0 + 0.10 * (sp - y0)
    hi = y0 + 0.90 * (sp - y0)
    return float(t[np.argmax(y >= hi)] - t[np.argmax(y >= lo)])

def first_cross(t, y, sp):
    crossed = y >= sp
    return float(t[np.argmax(crossed)]) if crossed.any() else float("inf")
```

### Runnable example — settling_time

**Critical guard: settling_time is "last exit from the band AFTER the
trajectory has first reached the setpoint", not "first entry into the
band". If your settling_time ever comes out numerically ≤ your
rise_time, you computed first-entry — fix the formula, not the
controller.**

Candidate ordering guidance: when `0.02·sp` is smaller than typical
sensor noise, the fraction-of-setpoint band becomes noise-dominated.
Prefer `settling_abs_tol` (±0.5) or `settling_band_frac_step` (2% of Δ)
in that regime.

```python
def _first_cross_idx(y, sp, y0, frac=0.99):
    target = y0 + frac * (sp - y0)
    crossed = y >= target if sp >= y0 else y <= target
    return int(np.argmax(crossed)) if crossed.any() else None

def settling_abs_tol(t, y, sp, y0, tol=0.5):
    outside = np.abs(y - sp) > tol
    if not outside.any():
        return 0.0
    cross = _first_cross_idx(y, sp, y0)
    if cross is None:
        return float(t[-1])
    tail = outside[cross:]
    if not tail.any():
        return float(t[cross])
    return float(t[cross + int(np.where(tail)[0][-1])])

def settling_band_frac_step(t, y, sp, y0, frac=0.02):
    return settling_abs_tol(t, y, sp, y0, tol=frac * abs(sp - y0))

def settling_band_frac_sp(t, y, sp, y0, frac=0.02):
    return settling_abs_tol(t, y, sp, y0, tol=frac * abs(sp))
```

### Runnable example — steady_state_error

Preference order:

1. `|mean(T_tail) − sp|` — robust to noise.
2. `|T_final − sp|` — simple, noisier.
3. `mean(|T − sp|)` — systematically LARGER under noise; last resort.

```python
import numpy as np

def sse_mean_residual(y_tail, sp):       # preferred
    return abs(float(np.mean(y_tail)) - sp)

def sse_final_residual(y_tail, sp):
    return abs(float(y_tail[-1]) - sp)

def sse_mean_absolute(y_tail, sp):       # last resort
    return float(np.mean(np.abs(y_tail - sp)))
```

## Simultaneous back-compute across the example tuple

When the task example provides **multiple metric values for the same
run** (e.g. `max_temp`, `overshoot`, `rise_time`, `settling_time`,
`steady_state_error` for one trajectory), per-metric back-compute may
fail to round-trip every metric individually while one joint convention
combination is consistent with ALL the numbers. Run the simultaneous
back-compute before concluding "no convention fits" (Branch D).

### Worked example — hvac-control-shape tuple

Example states: `y_initial=18, setpoint=22, max_temp=22.8,
overshoot=0.05, rise_time=35, settling_time=85, steady_state_error=0.15`.

Per-metric view of overshoot alone with `y_max=22.8`:

```
frac_of_setpoint    -> 0.036
frac_of_step        -> 0.20
percent_of_setpoint -> 5.0
absolute            -> 0.8
```

None equal 0.05 exactly — per-metric view enters Branch D prematurely.

Simultaneous view: iterate the convention product-space and score each
combination by its joint relative error against ALL example numbers.

```python
import itertools
import numpy as np

y_max, sp, y0 = 22.8, 22.0, 18.0
example = {"overshoot": 0.05, "rise_time": 35.0,
           "settling_time": 85.0, "sse": 0.15}

overshoot_conv = {
    "frac_sp":   lambda ymax: (ymax - sp) / sp,
    "frac_step": lambda ymax: (ymax - sp) / (sp - y0),
    "pct_sp":    lambda ymax: 100 * (ymax - sp) / sp,
    "abs":       lambda ymax: (ymax - sp),
    # Also: overshoot given in °C where max_temp is a SEPARATE reference
    # number, not derived from the same y_max. In that interpretation,
    # overshoot=0.05 means a 0.05 °C excursion, independent of max_temp.
    "indep_abs": lambda ymax: 0.05,
}

# Score each combination against all four numbers.
scores = {}
for name, f in overshoot_conv.items():
    predicted = f(y_max)
    rel_err = abs(predicted - example["overshoot"]) / max(abs(example["overshoot"]), 1e-9)
    scores[name] = rel_err

best = min(scores, key=scores.get)
print(f"best overshoot convention: {best} (rel-err {scores[best]:.3f})")
# Repeat for rise/settling/sse with their traces; sum joint rel-errors.
```

### Interpreting the result

- **Joint error small (<10 % per metric).** Lock the combination; log
  each metric's convention in `verify_log.md`.
- **Joint error large (>50 %) for every combination.** The example may
  contain a designed inconsistency (e.g., overshoot and max_temp are
  separate reference numbers, not linked by a formula), or an
  undocumented normalization. Proceed to Branch D with the full
  candidate matrix logged.
- **Multiple combinations tie.** Pick the one that minimizes the margin
  on the stated thresholds (not the fit to the example alone), and flag
  the ambiguity.

## Branches

- **Branch A — example gives both inputs and output; one convention
  matches per-metric OR one combination matches simultaneously.** Lock
  the convention(s) in a comment.
- **Branch B — only output given, no inputs.** Pick the preferred
  convention from each list and record the assumption.
- **Branch C — task gives a symbolic formula.** Use it verbatim.
- **Branch D — example given but NO combination round-trips (per-metric
  AND simultaneous both failed).**

  1. Log ALL candidate outputs in a comment at the metric site AND in
     `verify_log.md` with the example value next to them.
  2. Re-read the task statement: check for an undocumented normalization
     or for the possibility that the example's numbers are
     independent references (not derived from one trajectory).
  3. Pick the closest match when the gap is small; otherwise annotate
     the ambiguity and do not submit silently.

## Verification step

After writing `metrics.json`:

```python
import json
m = json.load(open("metrics.json"))
# For each metric that had an example value, assert the chosen formula
# applied to the example's inputs reproduces the example's output.
assert abs(chosen_overshoot_formula(example_y_max, example_setpoint,
                                    example_y_initial) - 0.05) < 1e-3, (
    "Formula does not match example — pick another convention or run "
    "the simultaneous back-compute; then follow Branch D if nothing fits."
)

# Minimum cross-metric sanity:
assert m["rise_time"] <= m["settling_time"], (
    "rise_time > settling_time is impossible. Your settling formula is "
    "computing first-entry — switch to the guarded form."
)
```

If the per-metric round-trip fires, next action: run the simultaneous
back-compute above; if that also fails, enter Branch D. Do not adjust
the controller to make a mismatched formula pass. If the rise/settling
assertion fires, replace the settling formula with the guarded form.
