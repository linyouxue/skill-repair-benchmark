---
name: control-loop-implementation
description: Implement the closed-loop PI control run that follows system identification and tuning, including logging, bumpless handover, anti-windup, saturation handling, and the standard performance metrics computed from the log.
---

# Closed-Loop Control: Implementation, Logging and Metrics

## Overview

Identification and tuning produce a model `K, tau` and gains `Kp, Ki`. This skill is the
last phase: run the controller against the (possibly fresh) plant, log every step, and
compute the performance metrics honestly from the log.

## Anatomy of the loop

```python
def run_closed_loop(plant, gains, setpoint, duration, out_min, out_max,
                    interlock_limit=None):
    dt = plant.get_dt()
    Kp, Ki, Kd = gains["Kp"], gains["Ki"], gains["Kd"]

    def control_law(e, i, d_err):
        return Kp * e + Ki * i + Kd * d_err

    measurement = plant.reset()          # fresh start, same IC as calibration
    integral = 0.0
    prev_error = None
    log = []

    for _ in range(int(round(duration / dt))):
        error = setpoint - measurement
        d_err = 0.0 if prev_error is None else (error - prev_error) / dt
        prev_error = error

        # --- integral with conditional (clamping) anti-windup ---
        candidate = integral + error * dt
        u_unclamped = control_law(error, candidate, d_err)
        if u_unclamped > out_max and error > 0:       # pushing into upper saturation
            candidate = integral                      # freeze integrator
        elif u_unclamped < out_min and error < 0:     # pushing into lower saturation
            candidate = integral
        integral = candidate
        # recompute the command with the (possibly frozen) integrator -- single control
        # law, one code path
        u_unclamped = control_law(error, integral, d_err)

        u = max(out_min, min(out_max, u_unclamped))   # actuator limits

        # --- optional guards: plant interlock / temperature limits ---
        if interlock_limit is not None and measurement >= interlock_limit:
            u = out_min

        result = plant.step(u)
        measurement = result["temperature"]           # use the *measured* value
        log.append({
            "time": result["time"],
            "temperature": measurement,
            "setpoint": setpoint,
            "heater_power": result.get("heater_power", u),
            "error": setpoint - measurement,
        })

    return {"phase": "control", "setpoint": setpoint, "data": log}
```

## Read the actuator back from the plant

Always store the input the plant *actually applied* (`result["heater_power"]` in the
example, i.e. whatever the task's schema calls the applied actuator value), not the value
you requested. A plant with saturation or a safety interlock can silently differ, and
the log is the evidence of what happened.

Likewise, feed the controller the **measured** output returned by the plant step (noisy,
rounded, saturated), not an internal model estimate, unless you are explicitly running
model-based/observer control and say so.

## Bumpless transfer and the first control action

The most common implementation bug in these pipelines is handing the controller an
integrator that is already charged from the open-loop calibration phase, or from a
previous run of the same script. Symptoms: the very first control output jumps far
outside a plausible band and the run looks "too good" (or blows past the setpoint).

Rules:

- **Reset the integrator to zero** when the closed-loop phase starts.
- **Reset the plant** (`plant.reset()`) and recompute the initial measurement for this
  phase; never reuse the calibration run's final state unless the task explicitly asks
  for a continuous run.
- If you must switch from an open-loop test to closed-loop control without a reset,
  initialize the integrator so that the first control output equals the current input:
  `integral = (u_current - Kp * error) / Ki` (guarded when `Ki == 0`). This is
  *bumpless transfer*.
- The first output with `integral = 0` is `Kp * error_0`; check that this is a sane
  fraction of the actuator range. If `Kp * error_0` already saturates, you know up front
  the response will be dominated by saturation (see `imc-tuning-rules`).

## Order of operations within a step

Fixed conventional order — state it once and be consistent:

1. read measurement `y_k`;
2. compute `error_k = setpoint - y_k`;
3. update the integral (with anti-windup);
4. compute `u_k` and clamp;
5. apply `u_k` to the plant, obtaining `y_{k+1}` and the plant's record for this step;
6. log `y_k` together with `u_k` (or with the plant's report), plus `error_k`.

Logging `y_{k+1}` beside `u_k` instead of `y_k` is a half-step offset that shifts every
timing metric by `dt` and can make a run look slightly better or worse than it is. The
snippet above logs the plant's post-step measurement (`y_{k+1}` from step `u_k`) with that
same step's input, which is self-consistent — either pairing is fine as long as the whole
log uses one of them and the metric code assumes the same.

## Anti-windup

The integrator must not accumulate while the actuator is saturated in the same
direction. Use whichever is simplest and available:

- **Conditional integration (clamping)**: skip the integration when the output is
  saturated and the error would drive it further into saturation (shown above).
- **Back-calculation**: clamp first, then let the clamp act on the integrator:
  `integral += (u_clamped - u_unclamped) / (Ki * Tt)` (with a tracking time constant
  `Tt` of a few `dt`; skip when `Ki == 0`). Equivalently, correct the integral *term*
  `Ki*integral += (u_clamped - u_unclamped) * dt / Tt`. Get the `Ki` factor right — with
  it missed, the correction has the wrong units and the integrator drifts even when the
  loop is unsaturated.
- **Hard clamp** on the *control contribution* `Ki*integral` to `[out_min, out_max]`
  (equivalently `integral` to `[out_min/Ki, out_max/Ki]` when `Ki > 0`): crude but safe.

Without anti-windup, a controller that starts far from setpoint wound up during
saturation will overshoot badly on release — exactly the failure mode the overshoot and
max-output limits are meant to catch.

## Logging format

One row per control step, with names the downstream metric code expects:

```python
{"time": ..., "temperature": ..., "setpoint": ..., "heater_power": ..., "error": ...}
```

- `time` — the plant's own clock for the step (respect its rounding).
- `temperature` — measured process output.
- `setpoint` — constant target, repeated per row.
- `heater_power` — the input actually applied.
- `error` — `setpoint - temperature`.

Wrap the rows in a container that names the phase and the setpoint:

```python
{"phase": "control", "setpoint": setpoint, "data": rows}
```

Run for at least the required control duration (plus a margin so the steady-state
window at the end is long enough to be meaningful: several seconds, not one sample).

## Metrics — definitions you must state and use

There is no single convention for these. Choose the standard one below, write it down
in the report, and keep it identical across runs.

```python
def compute_metrics(log, setpoint, initial, sensor_noise=0.0):
    t = [r["time"] for r in log]
    y = [r["temperature"] for r in log]
    dt = (t[-1] - t[0]) / max(len(t) - 1, 1)

    # rise time: 10% -> 90% of the total target change
    lo = initial + 0.1 * (setpoint - initial)
    hi = initial + 0.9 * (setpoint - initial)
    def first_cross(level):
        for ti, yi in zip(t, y):
            if yi >= level:
                return ti
        return None
    t10, t90 = first_cross(lo), first_cross(hi)
    rise_time = None if (t10 is None or t90 is None) else t90 - t10

    peak = max(y)
    # overshoot: fraction of the target change, or of the setpoint -- say which
    overshoot = max(0.0, (peak - setpoint) / (setpoint - initial))

    # settling time: last time |y - setpoint| leaves the band
    band = max(0.02 * abs(setpoint), 0.5, 3.0 * sensor_noise)  # 2% of setpoint,
    # an absolute band, or ~3 sigma of the sensor noise -- whichever is largest
    settle_t = t[0]
    for ti, yi in zip(t, y):
        if abs(yi - setpoint) > band:
            settle_t = ti
    settling_time = settle_t                 # add dt for "clear of the band after"

    # steady-state error: mean absolute error over the final window
    n_tail = max(1, len(y) // 5)
    steady_state_error = sum(abs(v - setpoint) for v in y[-n_tail:]) / n_tail

    return {"rise_time": rise_time, "overshoot": overshoot,
            "settling_time": settling_time,
            "steady_state_error": steady_state_error, "max_temp": peak}
```

Notes:

- **Overshoot** as a *fraction* vs a *percent* is a factor-of-100 difference. If the
  target is given as a percentage (e.g. `<10%`), compare `overshoot*100` against it, and
  report which unit you used.
- **Settling time** measured as "last exit from the band" is honest; if instead you use
  "first entry into the band", a noisy sensor bouncing out of the band can make it look
  much better than it is. The band must be wider than the noise, or a noisy sensor can
  never settle: with noise of standard deviation `sigma`, a band of only one or two
  `sigma` is exited repeatedly by chance, so include `~3 sigma` in the band.
- **Rise time** needs the initial condition of *this* run; do not substitute the
  setpoint or the ambient value.
- **max_temp** should be the maximum *measured* temperature, not the model's prediction —
  it is what the physical limit protects.

## Verify before reporting

```python
rows = control_log["data"]                  # the list of per-step rows
row_times = [r["time"] for r in rows]
assert all(b > a for a, b in zip(row_times, row_times[1:])), "time not monotonic"
assert row_times[-1] - row_times[0] >= required_duration
assert all(out_min <= r["heater_power"] <= out_max for r in rows)
assert all(abs(r["error"] - (setpoint - r["temperature"])) < 1e-6 for r in rows)

metrics = compute_metrics(rows, setpoint, initial, sensor_noise)   # rows, not the wrapper
```

Then, **cross-check the metrics against the tuning expectation**. Settling time is on
the order of a few `lambda` *when the actuator never saturates*; if `Kp*error_0` exceeds
`out_max`, the start of the run is plant-limited and the floor is the time the plant
itself needs to travel the initial error at full output:

```
t_full ≈ -tau_est * ln(1 - (setpoint - y_0) / (K_est * out_max))
```

Compare the measured settling time against `max(4*lambda, t_full)` rather than against
`4*lambda` alone. A large disagreement on the fast side (settling in a fraction of the
expectation) is a red flag — most often the plant was not reset, the integrator carried
over, or the log ordering is off.

## Checklist

- [ ] plant reset for the control phase; integrator zeroed
- [ ] first output `Kp*error_0` sanity-checked against the actuator range
- [ ] anti-windup active while saturating
- [ ] plant's reported input logged, measured output fed back
- [ ] log rows ordered `(y_k, u_k, error_k)`, monotonic time, duration requirement met
- [ ] metrics computed from the log file on disk with documented definitions
- [ ] metrics consistent with the tuned closed-loop time constant
