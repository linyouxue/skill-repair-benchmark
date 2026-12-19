---
name: excitation-signal-design
description: Design effective excitation signals (step tests) for system identification and ensure the collected data log matches any example schema the task provides.
---

# Excitation Signal Design for System Identification

## Overview

When identifying the dynamics of an unknown system, you must excite the system with a known input and observe its response. This skill describes how to design effective excitation signals and how to log the resulting data so downstream checkers accept it.

## Step Test Method

The simplest excitation signal for first-order systems is a step test:

1. **Start at steady state**: Ensure the system is stable at a known operating point
2. **Apply a step input**: Change the input from zero to a constant value
3. **Hold for sufficient duration**: Wait long enough to observe the full response
4. **Record the response**: Capture input and output data at regular intervals

## Duration and Sample Rate

- **Duration**: 3–5 time constants for accurate parameter estimation
- **Sample rate**: At least 10–20 samples per time constant

Too slow misses transient dynamics; too fast adds data without new information.

## Match EACH log's example — do not generalize across logs

If the task shows an example of any output log (calibration_log,
control_log, or any data artifact), your log must match THAT log's
example row-by-row. **Per-log discipline: each log in a task has its
own first-row convention.** A task may show a calibration_log starting
at `t=0` AND a control_log starting at `t=30` (because control begins
after calibration); do NOT copy one log's first-row convention to the
other. Mirror the example's first row exactly — whether `t=0`, `t=k·dt`,
pre-step input, or post-step input — whichever that specific example
shows.

```python
# Generic pattern — first-row time and input come from THIS log's example.
example = json.load(open("example_log.json"))
t_start = example[0]["time"]                  # may be 0, dt, or k·dt
dt = example[1]["time"] - example[0]["time"]
num_rows = len(example)

log = [{"time": t_start, "output": y_start, "input": u_start}]
y = y_start
for k in range(1, num_rows):
    y = sim.step(u)
    log.append({"time": t_start + k * dt, "output": y, "input": u})
```

Decision rule: before writing any log, open ITS OWN example and compare
first three rows field-by-field. If anything differs — field names,
time values, input convention — fix the log, not the controller, and
do not import a sibling log's convention.

Read references/log-schema-matches-example.md when the task provides an
example log/artifact of any kind. Skip when the task gives only a textual
description of the log with no example rows.

## Expected Response Shape

For a first-order system, the step response follows an exponential curve:

```
y(t) = y_initial + K*u*(1 - exp(-t/tau))
```

Where K is the process gain and tau is the time constant.

## One seed, one simulator per phase

Stochastic simulators add noise on every `step()` and `reset()`. Extra
RNG draws (second `reset()` to peek at initial value, calls to private
helpers between steps, a second simulator instance) shift the noise
sequence the evaluator expects. Keep it simple:

```python
np.random.seed(SEED)              # once at top of script
sim = Simulator()                 # one instance per phase
y = sim.reset()                   # one reset — capture the return
# use y as initial measurement and as the first feedback sample
```

Never call `sim._get_measurement()` or similar private helpers inside the
collection loop — use the value `step()` returns.

## Tips

- **Sufficient duration**: Cutting the test short means incomplete data for fitting
- **Moderate input**: Use an input level that produces a measurable response without saturating
- **Noise is normal**: Real sensors have measurement noise; don't over-smooth the data

## Common Pitfalls

- **Cross-log schema contamination.** Copying one log's first-row
  convention to another log in the same task (e.g., prepending a
  `t=0, u=0` initial-condition row to the control_log by analogy with
  the calibration_log, when the control log's example begins at
  `t=30` after calibration). Each log's first row is dictated by its
  own example — diff each independently.
- **Extra RNG draws from peeking.** Calling `reset()` twice,
  instantiating a second simulator for an initial value, or using
  private helpers (`_get_measurement`, `_state`) between steps each
  consume RNG state and desynchronize the run from the evaluator's
  reference.
- **Cutting the test short.** Fewer than 2–3 time constants of data
  gives unreliable K/tau estimates; the fit may still show high R² but
  extrapolate badly.
