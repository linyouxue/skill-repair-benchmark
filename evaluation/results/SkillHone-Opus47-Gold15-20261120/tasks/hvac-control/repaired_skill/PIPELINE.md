# Identify → Estimate → Tune → Control: End-to-End Pipeline

This bundle covers the four phases of a model-based controller workflow and how they
connect. Phases are usually requested as four deliverables in a fixed order; each one
consumes the previous phase's artifact, so run them as one script and write every
artifact as you go instead of reproducing numbers by hand.

## Using this bundle

- Some executors preload these skill bodies into context (often under a heading that
  says they are preloaded and authoritative). When that happens, **do not call a skill
  invocation tool for them** — the content is already available and re-invoking can
  fail or waste a turn.
- When skill bodies are *not* preloaded and a listing says to invoke a skill, use the
  documented invocation tool before relying on the procedure.
- Only invoke features that exist in the environment's tool list. Do not assume a
  specific invocation mechanism; check what is listed.

## Phase map

| Phase | Read | Produce | Skill |
|---|---|---|---|
| 1. Excitation / calibration | system object or simulator, its timestep and limits | calibration log (`phase`, test input level, `data` list of `{time, output, input}`) | `excitation-signal-design` |
| 2. Parameter estimation | calibration log | estimated parameters (`K`, `tau`, fit quality `r_squared`, `fitting_error`) | `first-order-model-fitting`, `scipy-curve-fit` |
| 3. Tuning | estimated parameters | controller gains (`Kp`, `Ki`, `Kd`, and the design parameter used, e.g. `lambda`) | `imc-tuning-rules` |
| 4. Closed-loop control + metrics | gains, setpoint, sim | control log (`phase`, `setpoint`, `data` with `time, temperature, setpoint, heater_power, error`) and metrics (rise time, overshoot, settling time, steady-state error, max output) | `control-loop-implementation`, `safety-interlocks` |

When the requested artifact schemas name their fields, use those exact field names
(e.g. an applied-input field, a measured-output field) — the table above describes
concepts, and `heater_power` / `temperature` are only the conventional names for an
actuator percentage and an output reading.

`control-loop-implementation` is the glue: it shows the loop skeleton, logging format,
bumpless handover from the open-loop test, and the metric definitions you will be
measured against.

## Order of work

1. **Read the simulator/plant source first.** Record the sign convention of the
   dynamics, the timestep `dt`, the initial condition, the ambient/baseline value, the
   output limits, the actuator limits, and any built-in safety interlock. These
   determine the input level and duration of the calibration step.
2. **Sanity-check the system's own equations** against the data the moment you have
   them: after one step of the plant from `y0` with input `u`, the first measurement
   should move in the direction the model equation implies and by a plausible amount.
3. **Calibrate** with a single sustained step from a known operating point, long enough
   to see the curve bend (see `excitation-signal-design`).
4. **Estimate** `K` and `tau` and check the fit quality before trusting them.
5. **Tune** with a lambda chosen from the metrics you must hit — verify the expectation
   numerically (see `imc-tuning-rules`).
6. **Control** closed loop on a *freshly reset* plant, starting from the same initial
   condition, and compute metrics with documented definitions.

## Cross-phase consistency checks

Run these before declaring any phase done; they catch the most common silent failures:

- The input actually applied in the calibration log matches the value recorded as the
  test level (and the baseline row's input is the pre-step level).
- The fitted steady-state output `y_ambient + K*u` is inside the plant's physical range;
  if the plant saturates, the step never reaches true steady state and the fit
  underestimates `tau` and overestimates `K`.
- The model's expected closed-loop time constant and the *measured* settling time agree
  within a factor of ~2. If not, the gains, the log ordering, or the metric
  computation is wrong — fix it, do not report both.
- The control log timestamps span at least the required control duration and the last
  sample really is at the setpoint.
- Every metric in the summary is computed from the control log on disk, not asserted.

## Signals that something is wrong

The loop "converged nicely" too early when:

- the measured temperature is already at the setpoint in the first few samples of the
  closed-loop run (the plant was not reset, or the calibration history leaked);
- the first control output is far outside a sane band (the controller was handed a
  hot integrator — see bumpless transfer in `control-loop-implementation`);
- a metric comes out implausibly small (settling in a fraction of `lambda`, zero rise
  time, zero steady-state error against a noisy sensor);
- the plant has a built-in safety interlock and either the calibration or the control
  log shows it triggering.

In each case, inspect the data, not just the final number, and re-run.

## Reporting

When summarizing, state each metric's value next to its acceptance target, and say how
it was computed. If a target is missed, say so plainly and explain the diagnosis —
a truthful partial result is more useful than a claimed pass.
