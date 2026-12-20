---
name: scipy-curve-fit
description: Use scipy.optimize.curve_fit for nonlinear least squares parameter estimation from experimental data, with correct step-response models for nonzero initial conditions, bounds, initial guesses and fit-quality diagnostics.
---

# Using scipy.optimize.curve_fit for Parameter Estimation

## Overview

`scipy.optimize.curve_fit` fits a model `y = f(x; p1, p2, ...)` to experimental data by
nonlinear least squares. It returns the fitted parameters and their covariance.

## Basic Usage

```python
from scipy.optimize import curve_fit
import numpy as np

def model(x, param1, param2):
    return param1 * (1 - np.exp(-x / param2))

popt, pcov = curve_fit(model, x_data, y_data)   # popt = [param1, param2]
```

## Fitting a First-Order Step Response

The model must match the data's starting point. If the output does not start at zero and
the input `u` is constant after the step, the correct form is:

```text
y(t) = y_ss + (y_0 - y_ss) * exp(-t / tau),     y_ss = y_baseline + K * u
```

which, with `y_0` and `u` known, parameterises as:

```python
import numpy as np
from scipy.optimize import curve_fit

y_initial = ...   # output at the moment of the step (y_0)
u = ...           # input magnitude after the step (u_1)

def step_response(t, K, tau):
    return y_initial + K * u * (1.0 - np.exp(-t / tau))

t_data = np.array([...])   # times measured from the step
y_data = np.array([...])   # outputs measured after the step

popt, pcov = curve_fit(
    step_response, t_data, y_data,
    p0=[K_guess, tau_guess],
    bounds=([K_min, tau_min], [K_max, tau_max]),
)
K_estimated, tau_estimated = popt
```

Only use `y_initial + K*u*(1 - exp(-t/tau))` when `y_initial` really is the rest value
at zero input. If the run started somewhere else, either pass the true `y_0` as
`y_initial` (the amplitude is then not `K*u` — see `first-order-model-fitting`), or fit
a fourth parameter `y_inf` and recover `K = (y_inf - y_baseline)/u`.

If the logged data include pre-step samples, slice them off before fitting and re-base
`t` to the step instant:

```python
step_idx = next(i for i, u_i in enumerate(inputs) if u_i != pre_step_input)
t_data = t_all[step_idx:] - t_all[step_idx]
y_data = y_all[step_idx:]
```

If the plant rounds the timestamps, use the returned times (re-based), not
`i * dt` recomputed by hand.

## Setting Initial Guesses (p0)

Bad `p0` causes `RuntimeError: Optimal parameters not found` or a local minimum. Estimate
from the data first:

```python
# amplitude reached at the end of the window
delta = y_data[-1] - y_initial
K_guess = max(delta, tiny) / u if u != 0 else tiny

# tau from the 63 % point of the observed change, corrected for an unfinished tail
frac = 0.632
y_63 = y_initial + 0.632 * delta          # 63 % of the *observed* change (biased low)
idx_63 = int(np.argmin(np.abs(y_data - y_63)))
tau_guess = max(t_data[idx_63], tiny)
```

Because the 63 %-of-observed-change shortcut biases `tau` low, use
`tau_guess = t_data[-1] / 2.0` as an alternative starting point when the data clearly
have not settled, and let the fit refine it.

## Setting Parameter Bounds

Bounds prevent physically impossible solutions (and keep `tau` away from zero, which
makes the model non-differentiable):

```python
bounds = (
    [lower_K, lower_tau],
    [upper_K, upper_tau],
)
```

Pick `upper_tau` from the physics or from a generous multiple of the run length (e.g.
10 × the test duration); pick `upper_K` from the plausible steady-state range divided by
the maximum input. Bounds of `[0, np.inf]` are usually too loose near `tau = 0`.

## Handling the fit failing

Common failures and what they mean:

| Symptom | Cause / fix |
|---|---|
| `RuntimeError: Optimal parameters not found` | poor `p0`, near-zero `tau`, or NaNs in the data — check inputs, tighten bounds, retry with a scanned `tau` grid |
| fit lands on a bound | data do not support the model (saturation, wrong start point, too short) |
| huge `pcov` diagonal | parameters are not identifiable from this data (e.g. `tau` ≫ test length) — run a longer test |

A robust fallback that needs no solver: grid-search `tau` over a log range. For each
candidate `tau`, the model is linear in the step amplitude `A`:

```
basis(t) = 1 - exp(-t/tau)          y_model(t) = y_initial + A * basis(t)
A_ls     = sum(basis * (y - y_initial)) / sum(basis**2)      # closed-form least squares
```

then `K = A_ls / u`. Choose the `tau` with the smallest residual
`sum((y - y_initial - A_ls*basis)**2)`. Use this when `curve_fit` refuses to converge; it
also gives you the residual-vs-`tau` curve, which is a useful diagnostic (a flat minimum
means `tau` is poorly identified, usually because the run is too short).

## Calculating Fit Quality

### R-squared (Coefficient of Determination)

```python
y_predicted = step_response(t_data, K_estimated, tau_estimated)
y_mean = float(np.mean(y_data))
ss_residuals = np.sum((y_data - y_predicted) ** 2)
ss_total = np.sum((y_data - y_mean) ** 2)
r_squared = 1 - (ss_residuals / ss_total) if ss_total > 0 else 0.0
```

### Root Mean Square Error (RMSE)

```python
residuals = y_data - y_predicted
rmse = np.sqrt(np.mean(residuals ** 2))
```

Report both. RMSE near the sensor noise level and `R² > 0.9` are the practical
acceptance criteria; otherwise the identified model is not to be trusted for tuning.

## Complete Example

```python
import numpy as np
from scipy.optimize import curve_fit


def fit_first_order_model(data, y_baseline, input_value,
                          y_initial=None, t_step=None):
    """
    Fit a first-order step response.

    data: list of {"time", "output", "input"} rows (input = input actually applied)
    y_baseline: rest value at zero input (ambient/bias)
    input_value: constant input after the step
    y_initial: output at the step instant; defaults to y_baseline
    t_step: time of the step; defaults to the first row

    Returns dict with K, tau, r_squared, fitting_error
    """
    data = [d for d in data if np.isfinite(d["output"])]
    t_all = np.array([d["time"] for d in data], dtype=float)
    y_all = np.array([d["output"] for d in data], dtype=float)

    if t_step is None:
        t_step = t_all[0]
    if y_initial is None:
        y_initial = y_baseline

    mask = t_all >= t_step
    t_data = t_all[mask] - t_step
    y_data = y_all[mask]
    if t_data.size < 3:
        raise ValueError("need at least 3 samples after the step to fit 2 parameters")

    def model(t, K, tau):
        return y_initial + K * input_value * (1.0 - np.exp(-t / tau))

    delta = float(y_data[-1] - y_initial)
    tiny = 1e-6
    K_guess = max(delta, tiny) / max(abs(input_value), tiny) * np.sign(input_value or 1.0)
    tau_guess = max(float(t_data[-1]) / 2.0, tiny)

    popt, _ = curve_fit(
        model, t_data, y_data,
        p0=[K_guess, tau_guess],
        bounds=([-np.inf, 1e-3], [np.inf, 10.0 * max(float(t_data[-1]), 1.0)]),
    )
    K, tau = (float(v) for v in popt)

    y_pred = model(t_data, K, tau)
    y_mean = float(np.mean(y_data))
    ss_res = float(np.sum((y_data - y_pred) ** 2))
    ss_tot = float(np.sum((y_data - y_mean) ** 2))
    r_squared = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    fitting_error = float(np.sqrt(np.mean((y_data - y_pred) ** 2)))

    return {"K": K, "tau": tau, "r_squared": r_squared, "fitting_error": fitting_error}
```

## Common Issues

1. **`RuntimeError`**: Optimal parameters not found
   - Try better initial guesses
   - Check that data is valid (no NaN, reasonable range)
   - Tighten `tau` bounds away from zero

2. **Poor fit (low R^2)**:
   - Data might not be from the step-response phase
   - System might not be first-order, or the input saturated during the run
   - Too much noise in measurements

3. **Unrealistic parameters**:
   - Add bounds to constrain solution
   - Check units are consistent
   - Convert `K` back to a plausible steady-state output (`y_baseline + K*u`) and compare
     with what the plant can physically reach
