---
name: pid-controller
description: Use this skill when implementing PID control loops for adaptive cruise control, vehicle speed regulation, throttle/brake management, or any feedback control system requiring proportional-integral-derivative control.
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

## Discrete-Time Implementation

```python
class PIDController:
    def __init__(self, kp, ki, kd, output_min=None, output_max=None):
        self.kp = kp
        self.ki = ki
        self.kd = kd
        self.output_min = output_min
        self.output_max = output_max
        self.integral = 0.0
        self.prev_error = 0.0

    def reset(self):
        """Clear controller state."""
        self.integral = 0.0
        self.prev_error = 0.0

    def compute(self, error, dt):
        """Compute control output given error and timestep."""
        # Proportional term
        p_term = self.kp * error

        # Integral term
        self.integral += error * dt
        i_term = self.ki * self.integral

        # Derivative term
        derivative = (error - self.prev_error) / dt if dt > 0 else 0.0
        d_term = self.kd * derivative
        self.prev_error = error

        # Total output
        output = p_term + i_term + d_term

        # Output clamping (optional)
        if self.output_min is not None:
            output = max(output, self.output_min)
        if self.output_max is not None:
            output = min(output, self.output_max)

        return output
```

## Anti-Windup

Integral windup occurs when output saturates but integral keeps accumulating. Solutions:

1. **Clamping**: Limit integral term magnitude
2. **Conditional Integration**: Only integrate when not saturated
3. **Back-calculation**: Reduce integral when output is clamped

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


## ACC Distance Control: Cascaded Architecture

For Adaptive Cruise Control, do **NOT** map distance error directly to acceleration with a single PID. Use a **cascaded (outer/inner) loop**:

```
# Outer loop: distance -> speed adjustment
safe_distance = minimum_gap + time_headway * ego_speed   # e.g., 10 + 1.5 * v
distance_error = distance - safe_distance                # positive = too far
speed_adjustment = distance_pid.compute(distance_error, dt)
target_speed = lead_speed + speed_adjustment             # track lead + correction

# Inner loop: speed -> acceleration
speed_error = target_speed - ego_speed
acceleration_cmd = speed_pid.compute(speed_error, dt)
acceleration_cmd = clip(acceleration_cmd, a_min, a_max)
```

This structure closes steady-state distance error without fighting the speed loop.

### Recommended Starting Gains (ACC)

| Loop | Kp | Ki | Kd | Notes |
|------|------|------|------|-------|
| Distance (outer) | **0.5 – 1.0** | **0.1 – 0.3** | 0.0 – 0.1 | Ki is REQUIRED to drive SSE below 1–2 m within ~10 s |
| Speed (inner)    | 1.5 – 2.5    | 0.0 – 0.2    | 0.0 – 0.1 | Keep inner loop faster than outer |

**Warning — persistent steady-state error:** Gains like `kp=0.2, ki=0.1, kd=0.1` on the distance loop are **too weak** and leave steady-state distance error >2 m during sustained follow phases (observed failure: mean |error| ≈ 2.56 m over a 10 s follow window). Low Kp combined with low Ki cannot close the gap fast enough before the lead-vehicle profile changes again. Start at `kp=0.8, ki=0.2, kd=0.05` and verify `mean(|distance_error|) < 1.0 m` over a 10 s steady follow window to leave margin against the 2 m spec.

### Worked Validation Check

After running the 150 s simulation, compute on the follow-mode rows within a sustained window (e.g., t ∈ [50, 60] s):

```python
follow = df[(df.time.between(50, 60)) & (df['mode'] == 'follow')]
assert follow['distance_error'].abs().mean() < 1.0   # margin vs. 2.0 m spec
```

If the mean exceeds ~1.5 m, increase Ki first (e.g., 0.2 → 0.3), then Kp.

### Mode Transitions and Integrator State

ACC switches between `cruise`, `follow`, and `emergency`. The integrator carries hidden state across modes and will corrupt the next phase if mishandled:

- **On entering `follow` from `cruise` or `emergency`:** reset the **distance** PID integrator (`distance_pid.reset()`). The cruise/emergency phase accumulated irrelevant distance error (lead was absent or TTC-dominated).
- **On entering `cruise` from `follow`:** reset the **distance** PID integrator; the speed PID integrator may be preserved to maintain set-speed tracking.
- **On entering `emergency`:** bypass both PIDs and command `a_min` directly; reset both integrators on exit.
- **Optional seeding:** when entering `follow`, seed `distance_pid.integral = 0` rather than leaving stale accumulation from a prior follow episode.

### Anti-Windup Caveat for ACC

Be careful not to over-constrain the integrator. Clamping `integral` too tightly (e.g., ±1.0) or using strict conditional integration whenever acceleration saturates will **prevent** the integral term from ever reaching the value needed to close a 2–4 m steady-state distance error. Guidelines:

- Only freeze integration when the output is saturated **and** the error would push it further into saturation (sign check).
- If using clamping, size the integral clamp so that `ki * integral_clamp` can span the full acceleration range (e.g., with `ki=0.2`, allow `|integral| ≤ 15` so the integral term alone can contribute ±3 m/s² equivalent via the outer loop).
- Prefer back-calculation over hard clamping for the distance loop.
