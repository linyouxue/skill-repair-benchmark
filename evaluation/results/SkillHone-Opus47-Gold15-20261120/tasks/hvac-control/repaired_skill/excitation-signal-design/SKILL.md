---
name: excitation-signal-design
description: Design effective excitation signals (step tests) for system identification and parameter estimation in control systems, including duration, sample density, log format and safety during open-loop tests.
---

# Excitation Signal Design for System Identification

## Overview

When identifying the dynamics of an unknown system, you must excite the system with a
known input and observe its response. This skill describes how to design effective
excitation signals for parameter estimation.

## Step Test Method

The simplest excitation signal for first-order systems is a step test:

1. **Start at steady state**: Ensure the system is stable at a known operating point
2. **Apply a step input**: Change the input from zero to a constant value
3. **Hold for sufficient duration**: Wait long enough to observe the full response
4. **Record the response**: Capture input and output data at regular intervals

Convert "the right duration" and "the right input" from the model below rather than
guessing. A typical first-order thermal system with an actuator range of 0–100 % is
characterised by one step at a mid-range input for several multiples of its time
constant; the ratio of the two is what matters, not the absolute numbers.

## Choosing the input level

| Consideration | Guidance |
|---|---|
| **Measurable response** | The step must move the output by clearly more than the sensor noise (aim for ≫ 5× the noise std over the run) |
| **No saturation** | Choose `u` such that the predicted final output stays below any physical/safety limit and the actuator is not clamped |
| **No interlock** | Check the plant's built-in safety limit; if the predicted steady state approaches it, lower `u` |
| **Linearity** | First-order thermal models are usually linear in `u`, but avoid inputs that drive the system into a secondary regime (fan threshold, valve regime change) |

Rough sizing: the steady-state change is `K * u` (see `first-order-model-fitting`). If
`K` is unknown, start with a modest mid-range input, check the first few samples, and
continue the same step rather than restarting with a different level (a changed input
mid-test breaks the single-step identification).

## Duration Guidelines

The test should run long enough to capture the system dynamics:

- **Minimum**: 2-3 time constants to see the response shape
- **Recommended**: 3-5 time constants for accurate parameter estimation
- **Rule of thumb**: If the output appears to have settled, you've collected enough data

If the time constant is unknown before the test, use a two-stage approach: run a short
probe long enough to estimate `tau` from the 63 % point, then (optionally) extend the
test to 3-5 `tau` before trusting `K`. Any explicit minimum duration or minimum sample
count stated in the task is a *floor*, not a target — exceeding it costs nothing and
insulates you from sensor noise.

## Sample Rate Selection

Choose a sample rate that captures the transient behavior:

- Too slow: Miss important dynamics during the rise phase
- Too fast: Excessive data without added information
- Good practice: At least 10-20 samples per time constant

In practice the plant dictates the sample rate: use the simulation/poll interval `dt`
the plant exposes and step it that often. For a first-order system this is almost always
dense enough. Also confirm the number of *logged* samples, not just the duration: a 30 s
run at a 1 s interval is 31 rows if you log the t = 0 row, 30 if you do not.

## Data Collection

During the step test, record:
- Time (from start of test)
- Output measurement (with sensor noise)
- Input command

```python
# Example data collection pattern
data = []
for step in range(num_steps):
    result = system.step(input_value)
    data.append({
        "time": result["time"],
        "output": result["output"],
        "input": result["input"],
    })
```

### Include the pre-step point

The baseline `y_0` and the pre-step input `u_0` are part of the identification. Log one
row at `t = 0` (before any input is applied) with the *initial* output and the *initial*
input, then the rows after the step. Without that first row, the fit has to guess the
starting point:

```python
data = [{"time": 0.0, "output": initial_reading, "input": 0.0}]   # pre-step
for _ in range(num_steps):
    result = system.step(input_value)                              # step applied here
    data.append({"time": result["time"], "output": result["output"], "input": input_value})
```

Make sure the recorded input on each row is the value actually applied in that step, and
that the calibration log also records the constant test level as a top-level field —
downstream consumers and reviewers look for both.

### Respect the plant's own rounding

If the plant rounds timestamps and outputs, log what it returned. Recomputing
`time = i * dt` yourself silently drifts from the plant clock and creates a one-step
offset between input and output.

## Expected Response Shape

For a first-order system, the step response follows an exponential curve:
- Initial: Output at the starting value
- Rising: Exponential approach toward the new steady state
- Final: Asymptotically approaches the steady-state value

The response follows: `y(t) = y_ss + (y_0 - y_ss) * exp(-t/tau)` with
`y_ss = y_baseline + K*u`.

Where `K` is the process gain and `tau` the time constant.

## Safety during open-loop testing

There is no feedback to pull the output back, so guard the test explicitly:
stop or cut the input if the output crosses the plant's safe limit, and log whether the
interlock fired. Details in `safety-interlocks`.

## Tips

- **Sufficient duration**: Cutting the test short means incomplete data for fitting
- **Moderate input**: Use an input level that produces a measurable response without
  saturating
- **Noise is normal**: Real sensors have measurement noise; don't over-smooth the data
- **One good test**: A single well-executed step test often provides sufficient data
- **Plot or print the first few and last few rows** to confirm the input actually changed
  and the output actually rose before moving to estimation
