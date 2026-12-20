---
name: first-order-model-fitting
description: Fit first-order dynamic models to experimental step response data and extract K (gain) and tau (time constant) parameters, with the correct step-response form, steady-state reasoning and fit-quality checks.
---

# First-Order System Model Fitting

## Overview

Many physical systems (thermal, electrical, mechanical) exhibit first-order dynamics.
This skill explains the mathematical model and how to extract parameters from
experimental data. The most common mistake is using a step-response expression that is
only valid when the output starts at zero — read the "Worked form" section first.

## The First-Order Model

The dynamics are described by:

```
tau * dy/dt + y = y_baseline + K * u
```

Where:
- `y` = output variable (e.g., temperature, voltage, position)
- `u` = input variable (e.g., power, current, force)
- `K` = process gain (output change per unit input at steady state)
- `tau` = time constant (seconds) - characterizes response speed
- `y_baseline` = output at rest with zero input (ambient temperature, bias voltage, ...)

Equivalently `dy/dt = (K*u + y_baseline - y) / tau`, which is the form simulators usually
integrate with an Euler step of `dt`.

## Step Response Formula

Apply a step at `t = 0` from `u = u_0` (usually 0) to `u = u_1`, starting at
`y(0) = y_0`. The solution is:

```
y(t) = y_ss + (y_0 - y_ss) * exp(-t / tau)
y_ss = y_baseline + K * u_1
```

where `y_ss` is the new steady state. The whole response is expressed by how far `y_0`
is from `y_ss`, and how fast it gets there.

### Worked form depending on the data you have

**Case A — baseline known (`y_baseline`), start exactly at rest (`y_0 = y_baseline`).**
This is the textbook case:

```
y(t) = y_baseline + K * u_1 * (1 - exp(-t / tau))
```

**Case B — only the starting value `y_0` is known** (common for simulators that start at
ambient but may have noise, a warm room, or a pre-step offset). Then:

```
y(t) = y_0 + (y_ss - y_0) * (1 - exp(-t / tau))
     = y_0 + K * u_1 * (1 - exp(-t / tau))        only when y_0 = y_baseline
```

If `y_0 != y_baseline`, the amplitude is `(y_ss - y_0)`, not `K * u_1`. Do not assume
`y_0 = y_baseline` unless the data confirm it.

**Case C — data start before the input change.** Use piecewise time relative to the step:

```
tau_meas = 0 for t < t_step
time_since_step = t - t_step  (subtract the dead zone or the pre-step samples)
```

Mixing pre-step samples into an exponential fit drags `tau` up and `K` down.

## Extracting Parameters

### Process Gain (K)

At steady state (t -> infinity), the exponential term vanishes:

```
y_ss = y_baseline + K * u_1
K = (y_ss - y_baseline) / u_1
```

From *incomplete* data (the common case), do not plug the last sample in as `y_ss`.
Instead fit `K` as a free parameter, or use the 63 % point (below) to get `tau` and then
`K = (y(t) - y_0) / (u_1 * (1 - exp(-t/tau)))`, averaged/adjusted over all samples.

### Time Constant (tau)

The time constant is the 63.2 % rise point:

At `t = tau`:
```
y(tau) = y_ss + (y_0 - y_ss) * exp(-1)
       = y_ss - 0.368 * (y_ss - y_0)
       = y_0 + 0.632 * (y_ss - y_0)
```

So tau is the time to cover 63.2 % of the total output change. Because `y_ss` is unknown
when the test is short, the 63 %-of-*observed*-change shortcut is biased low; prefer a
real curve fit with `K` and `tau` both free.

### Sanity: how long does the test need to be?

Useful fractions of the final change by elapsed time in units of `tau`:

| elapsed | fraction of final change |
|---|---|
| 1 tau | 63.2 % |
| 2 tau | 86.5 % |
| 3 tau | 95.0 % |
| 4 tau | 98.2 % |
| 5 tau | 99.3 % |

If your data end at, say, 1.2 tau, the last sample is only ~70 % of the final change;
fitting an asymptote through that short an arc gives a reliable `tau` but a `K` that must
be extrapolated. Invert the table to estimate `tau` from the fraction reached at the end:
with `f` the fraction of the final change observed at `t_end`, `tau ≈ t_end / (-ln(1-f))`.
When you cannot see the end of the curve, treat `K` as an extrapolation and check the
result against the actuator and the plant's plausible range.

## Model Function for Curve Fitting

```python
def step_response(t, K, tau, y_0, u_1):
    """First-order step response; y_0 is the output at the moment of the step."""
    return y_0 + K * u_1 * (1.0 - np.exp(-t / tau))
```

When fitting, fix `y_0` (the first accepted sample at the step) and `u_1` (the known
applied input), leaving `K` and `tau` as unknowns:

```python
def model(t, K, tau):
    return y_0 + K * u_1 * (1.0 - np.exp(-t / tau))
```

If the baseline is unknown too, or the pre-step data are noisy, fit
`(t, K, tau, y_baseline)` with 4 parameters instead of asserting `y_0 = y_baseline`.

## Practical Tips

1. **Use rising-portion data**: the step-response formula applies from the step onward.
2. **Exclude or shift the pre-step region** rather than including flat samples.
3. **Handle noisy data**: fitting averages out measurement noise; smoothing the data
   first biases `tau` and can hide a saturation event.
4. **Check units**: `K` has units of output per input (e.g. °C per % power).
5. **Account for rounding and quantization**: if the plant rounds the measurement, the
   first few samples carry more relative error — don't weight them specially, but don't
   read `y_0` off a single sample either; take the mean of the first one or two.
6. **Saturation invalidates the model**: if the input was clamped by the plant, or the
   plant's own safety interlock fired, the response is no longer first-order-in-`K*u`.

## Quality Metrics

After fitting, calculate:

- **R-squared (R^2)**: how well the model explains the variance of the data — want
  `> 0.9`; below ~0.8 means the first-order form does not describe the data.
- **Fitting error**: RMS difference between model and data, in output units; compare it
  to the sensor noise level to see whether the residual is just noise.

```python
residuals = y_measured - y_model
y_mean = float(np.mean(y_measured))
ss_res = np.sum(residuals**2)
ss_tot = np.sum((y_measured - y_mean)**2)
r_squared = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0.0
fitting_error = np.sqrt(np.mean(residuals**2))
```

Report both alongside `K` and `tau` — they are the evidence that the identified model can
be trusted for tuning.
