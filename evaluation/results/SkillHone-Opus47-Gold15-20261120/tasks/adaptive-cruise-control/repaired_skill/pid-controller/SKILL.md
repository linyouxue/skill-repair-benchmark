---
name: pid-controller
description: Use this skill when implementing PID control loops for adaptive cruise control, vehicle speed regulation, throttle/brake management, or any feedback control system requiring proportional-integral-derivative control, and when choosing or tuning the gains that such a loop will run with.
---

# PID Controller Implementation

## Overview

A PID (Proportional-Integral-Derivative) controller is a feedback control mechanism used in industrial control systems. It continuously calculates an error value and applies a correction based on proportional, integral, and derivative terms.

## Control Law

```
output = Kp * error + Ki * integral(error) + Kd * derivative(error)
```

Where:
- `error` = setpoint - measured_value
- `Kp` = proportional gain (reacts to current error)
- `Ki` = integral gain (reacts to accumulated error)
- `Kd` = derivative gain (reacts to rate of change)

## Constructor and Interface Contract

When a task states the expected interface (class name, constructor arguments, methods), implement
**exactly** that interface. Extra optional keyword arguments with defaults are usually safe; extra
required arguments, renamed methods, or reordered positional parameters are not.

```python
class PIDController:
    def __init__(self, kp, ki, kd):        # keep this signature; optional extras get defaults
        self.kp, self.ki, self.kd = kp, ki, kd
        self.output_min = None             # optional; caller may set after construction
        self.output_max = None
        self.reset()

    def reset(self):
        """Clear controller state (integral and derivative memory)."""
        self.integral = 0.0
        self.prev_error = 0.0
        self._initialized = False

    def compute(self, error, dt):
        """Compute control output given error and timestep; returns float."""
        p_term = self.kp * error

        self.integral += error * dt
        i_term = self.ki * self.integral

        if self._initialized and dt > 0:
            derivative = (error - self.prev_error) / dt
        else:
            derivative = 0.0               # first call has no history; a spike here is a bug
        d_term = self.kd * derivative
        self.prev_error = error
        self._initialized = True

        output = p_term + i_term + d_term

        unclamped = output
        if self.output_min is not None:
            output = max(output, self.output_min)
        if self.output_max is not None:
            output = min(output, self.output_max)
        if output != unclamped:
            self.integral -= error * dt    # back-calculation: undo the integral step we could not use
        return float(output)
```

If the caller passes limits through the constructor (`PIDController(kp, ki, kd, output_min=..., output_max=...)`),
accept them as keyword arguments with `None` defaults so that the short three-argument form still works.

## Initialisation on Mode Change

A controller must be reset whenever its **error signal changes meaning**, otherwise the stale integral
term produces a large bogus command on the first step of the new regime:

- switching from speed error to distance/follower error,
- a lead vehicle appearing or disappearing,
- leaving and re-entering an emergency-braking state,
- any other setpoint or feedback-source change.

Do the reset in the mode-selection code, not in `compute()`. Keep a previous-mode marker (or explicit
`reset()` calls) so the reset happens exactly once per transition.

## Anti-Windup

Integral windup occurs when output saturates but integral keeps accumulating. Solutions:

1. **Clamping**: Limit integral term magnitude
2. **Conditional Integration**: Only integrate when not saturated
3. **Back-calculation**: Reduce integral when output is clamped

Windup matters most in exactly the situation where the plant is limited: a vehicle that can only
accelerate at its maximum rate will sit saturated for seconds while a naive integral accumulates a
term many times larger than the setpoint. Expect to need anti-windup, and clamp the *final* command
to the plant's physical limits too (see the `vehicle-dynamics` skill).

## Tuning Guidelines

**Manual Tuning:**
1. Set Ki = Kd = 0
2. Increase Kp until acceptable response speed
3. Add Ki to eliminate steady-state error
4. Add Kd to reduce overshoot

**Effect of Each Gain:**
- Higher Kp -> faster response, more overshoot
- Higher Ki -> eliminates steady-state error, can cause oscillation
- Higher Kd -> reduces overshoot, sensitive to noise

### Saturation-dominated loops

Before tuning, work out whether the loop can even be unsaturated. A proportional term that already
exceeds the output limit at the initial error behaves as pure bang-bang control until the error
shrinks, so most `Kp` values give the identical, acceleration-limited response — and the ramp rate,
not the gain, sets the rise time. Check the arithmetic first; several gains in the "tuned" grid will
then be indistinguishable rather than mysteriously equal.

### Gain search workflow

When a task asks for tuned gains, keep tuning **offline** and keep the simulator's interface clean:

1. Make the plant usable as a pure function: `run(config, data) -> trace` where `config` already
   contains `pid_speed`/`pid_distance` gains, and every run starts from fresh controllers.
2. Drive the search from a **separate** tuning script (not imported by the deliverable simulator)
   that deep-copies the base config, overwrites the gains, runs the plant, and scores the result.
3. Score with a criterion that is defined, not argmax-min: prefer a lexicographic key or an explicit
   violation count (see `simulation-metrics`).
4. Persist only the winning gains to the results file, then re-run the deliverable end to end and
   confirm the recorded gains reproduce the numbers that made them win.
5. Keep the gains inside any stated search range; a gain on the boundary is usually a sign the range
   or the scoring is wrong, so re-check before shipping it.

Do not put the search inside the deliverable simulator. Loading gains from a file at runtime is a
common explicit requirement, and a search-in-simulator fails it even if the numbers are good.

### Tuning two cascaded loops

When a speed loop and a distance loop both feed one actuator:

- Tune the inner/primary loop (typically speed) first against its own metric (rise time, overshoot).
- Then tune the distance loop while **holding the speed gains fixed**.
- Decide explicitly how the two commands combine (e.g. `min(distance_cmd, speed_cmd)`) and clamp
  once, at the end.
- For a distance/follower loop, an error sign error or a doubled `dt` produces outputs that look
  plausible per step but never converge; if a sweep returns essentially the same score for every
  gain, stop tuning and verify the loop's error direction and plant model first.

## Supporting Files

- `reference/pid.py` — the minimal `PIDController` above (three-argument form, optional limits).
- `reference/tune_gains.py` — offline grid-search helper that searches gains through a
  caller-supplied plant function and writes a results YAML; demonstrates the tuning workflow
  without embedding any gains.
