---
name: pid-controller
description: Use this skill when implementing PID control loops for vehicle speed regulation, throttle/brake management, cascaded setpoint loops, or any feedback control system requiring proportional-integral-derivative control.
---

# PID Controller Implementation

## Overview

A PID controller is a feedback control mechanism that computes an error between
a setpoint and a measured value, and applies a correction from proportional,
integral and derivative terms. In a cascade, one loop's output becomes the next
loop's setpoint, and each term's bookkeeping must belong to its own loop.

## Control Law

```
output = Kp * error + Ki * integral(error) + Kd * derivative(error)
```

Where `error = setpoint - measured_value`, `Kp` reacts to current error, `Ki`
to accumulated error, and `Kd` to its rate of change.

## Discrete-Time Implementation

```python
class PIDController:
    def __init__(self, kp, ki, kd, output_min=None, output_max=None):
        self.kp, self.ki, self.kd = kp, ki, kd
        self.output_min, self.output_max = output_min, output_max
        self.integral = 0.0
        self.prev_error = 0.0

    def reset(self):
        """Clear controller state. Episode boundaries only — never per step."""
        self.integral = 0.0
        self.prev_error = 0.0

    def compute(self, error, dt):
        p_term = self.kp * error
        d_term = self.kd * ((error - self.prev_error) / dt if dt > 0 else 0.0)
        self.prev_error = error
        output = p_term + self.ki * self.integral + d_term   # integral added by caller
        if self.output_min is not None:
            output = max(output, self.output_min)
        if self.output_max is not None:
            output = min(output, self.output_max)
        return output
```

Integral accumulation belongs to the gated path below, not inside `compute()`.

## Anti-Windup

Integral windup occurs when the output saturates but the integral keeps
accumulating. Techniques: clamp the integral magnitude, integrate
conditionally, or back-calculate from the clamped output.

Whichever technique is used, the saturation condition must read the band of the
quantity *this* controller commands. A loop whose output is a setpoint for a
downstream loop commands a range, not an actuator — gate it on its own clamp,
or on the downstream loop's saturation state if cross-loop windup matters.

```python
def integrate(controller, error, output, dt):
    """Accumulate only where this loop's own band is not saturated."""
    lo, hi = controller.output_min, controller.output_max
    saturated = (lo is not None and output <= lo) or (hi is not None and output >= hi)
    if not saturated:
        controller.integral += error * dt
```

`reset()` is not an anti-windup technique. It clears the history the loop needs
to remove steady-state error, and calling it inside the stepping loop makes the
controller proportional at that site. Reset only across episode boundaries; a
mode switch — a change of gains, setpoints or targets within one run — is not
one, because the plant state and its accumulated error carry across it.

Decision rule: if a residual error survives a change in `Kp`/`Ki`, the loop's
mechanism is at fault, not its constants. Four structural readings, four
different fixes — a non-zero `reset()` count means the history was wiped; an
integral that does not move means it was gated by the wrong band; a command held
at its limit for more than ~1 s while the quantity it reacts to is not in an
emergency means the residual is *pegged*, so the error sign or channel is wrong;
and a standing error larger than the reach of the loop's own output band means
the loop is *authority-limited*, so no gain inside that band can null it.

The last of these is a check to run **before the first candidate**, not a
diagnosis to reach after a sweep: compare the standing error against the outer
loop's output band in one subtraction. A sweep inside a band that cannot reach
the target explores a space the answer is not in, and its flat result will be
read as "needs more samples". A standing error larger than the band is a
topology finding — acceleration-level rather than speed-level output, or a
direct feedforward path — and never a gain finding; widening the band until the
offset fits makes the check green with the design unchanged.

Read references/anti-windup-scope.md when the output of one controller feeds
the setpoint of another, when a residual error is insensitive to gain, when the
command sits at a limit for more than a step or two, or when `reset()` appears
anywhere in the stepping path.
Skip when every controller writes directly to its own final actuator, gains
respond normally to tuning, and no state wipe occurs inside the loop.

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

## Common Pitfalls

- **One anti-windup flag shared by cascaded loops**: the flag was written for
  the loop that commands the actuator and reused by an outer loop that commands
  only a setpoint. Each loop needs its own saturation test against its own band.
- **Clearing state where you meant to limit it**: a per-step `reset()` and a
  saturated gate produce the same zero-integral symptom but need opposite
  remedies. Both are structural; neither is fixed by a gain sweep.
- **Smoothing a wrong error, or a band too narrow to hold it**: a
  bumpless-transfer term, a widened clamp band, or a raised emergency threshold
  all make a mis-sized loop behave smoothly. If the error was wrong-signed,
  read from the wrong channel, or larger than the band that must null it, the
  smooth version is wrong with better manners — route it to the channel
  classification or to the cascade topology, not to the gains, and never widen
  the band to admit the observed behaviour.
- **Treating a structural defect as a tuning problem**: repeated gain searches
  that all plateau near the same residual error indicate the loop's mechanism,
  not its constants. Compare the standing error against the output band first,
  then inspect the integrator history — movement *and* reset count — and the
  command's time at its limit, before the next sweep.
