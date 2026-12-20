---
name: pid-controller
description: Use this skill when implementing PID control loops for adaptive cruise control, vehicle speed regulation, throttle/brake management, or any feedback control system requiring proportional-integral-derivative control.
---

# PID Controller Implementation
## Overview
A PID (Proportional-Integral-Derivative) controller is a feedback control mechanism used in industrial control systems. It continuously calculates an error value and applies a correction based on proportional, integral, and derivative terms.
## Required Interface
The task specifies this exact class shape — keep it, even if you add optional extras:
```python
class PIDController:
    def __init__(self, kp, ki, kd):
        ...
    def reset(self):
        ...
    def compute(self, error, dt) -> float:
        ...
```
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
        p_term = self.kp * error
        self.integral += error * dt
        i_term = self.ki * self.integral
        derivative = (error - self.prev_error) / dt if dt > 0 else 0.0
        d_term = self.kd * derivative
        self.prev_error = error
        output = p_term + i_term + d_term
        if self.output_min is not None:
            output = max(output, self.output_min)
        if self.output_max is not None:
            output = min(output, self.output_max)
        return output
```
## Separate Instances Per Loop
Speed and distance control are two independent loops. Create two `PIDController` instances (`pid_speed`, `pid_distance`) with distinct gains, and `reset()` both at the start of every simulation/tuning run so state does not leak between evaluations.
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
**Gain ranges to respect when writing `tuning_results.yaml`:** `kp` in `(0, 10)` strictly positive, `ki` in `[0, 5)`, `kd` in `[0, 5)`. Reject any grid point outside those bounds.
