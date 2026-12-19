---
name: imc-tuning-rules
description: Calculate PI/PID controller gains using Internal Model Control (IMC) tuning rules for first-order systems.
---

# IMC Tuning Rules for PI/PID Controllers

## Overview

Internal Model Control (IMC) is a systematic method for tuning PI/PID controllers based on a process model. Once you've identified system parameters (K and tau), IMC provides controller gains.

## Why IMC?

- **Model-based**: Uses identified process parameters directly
- **Single tuning parameter**: Just choose the closed-loop speed (lambda)
- **Guaranteed stability**: For first-order systems, always stable if model is accurate
- **Predictable response**: Closed-loop time constant equals lambda

## IMC Tuning for First-Order Systems

For a first-order process with gain K and time constant tau:

```
Process: G(s) = K / (tau*s + 1)
```

The IMC-tuned PI controller gains are:

```
Kp = tau / (K * lambda)
Ki = Kp / tau = 1 / (K * lambda)
Kd = 0  (derivative not needed for first-order systems)
```

Where:
- `Kp` = Proportional gain
- `Ki` = Integral gain (units: 1/time)
- `Kd` = Derivative gain (zero for first-order)
- `lambda` = Desired closed-loop time constant (tuning parameter)

## Choosing Lambda (λ)

Lambda controls the trade-off between speed and robustness:

| Lambda | Behavior |
|--------|----------|
| `lambda = 0.1 * tau` | Very aggressive, fast but sensitive to model error |
| `lambda = 0.5 * tau` | Aggressive, good for accurate models (NOT recommended with sensor noise) |
| `lambda = 1.0 * tau` | Moderate, balanced speed and robustness (DEFAULT) |
| `lambda = 2.0 * tau` | Conservative, robust to model uncertainty |

**Default recommendation**: Use `lambda >= 1.0 * tau` whenever sensor noise is present. Aggressive `lambda = 0.5*tau` tends to produce raw-sample overshoot that can exceed targets even when a smoothed view looks fine, and it increases the chance that agent-reported metrics diverge from verifier-recomputed metrics on raw data.

For noisy systems or uncertain models, use larger lambda.
For precise models and fast response needs, use smaller lambda — but validate overshoot on raw unfiltered samples.

## Implementation

```python
def calculate_imc_gains(K, tau, lambda_factor=1.0):
    """
    Calculate IMC-tuned PI gains for a first-order system.

    Args:
        K: Process gain
        tau: Time constant
        lambda_factor: Multiplier for lambda (default 1.0 = lambda equals tau)

    Returns:
        dict with Kp, Ki, Kd, lambda
    """
    lambda_cl = lambda_factor * tau

    Kp = tau / (K * lambda_cl)
    Ki = Kp / tau
    Kd = 0.0

    return {
        "Kp": Kp,
        "Ki": Ki,
        "Kd": Kd,
        "lambda": lambda_cl
    }
```

## PI Controller Implementation

```python
class PIController:
    def __init__(self, Kp, Ki, setpoint):
        self.Kp = Kp
        self.Ki = Ki
        self.setpoint = setpoint
        self.integral = 0.0

    def compute(self, measurement, dt):
        """Compute control output."""
        error = self.setpoint - measurement

        # Integral term
        self.integral += error * dt

        # PI control law
        output = self.Kp * error + self.Ki * self.integral

        # Clamp to valid range
        output = max(output_min, min(output_max, output))

        return output
```

## Expected Closed-Loop Behavior

With IMC tuning, the closed-loop response is approximately:

```
y(t) = y_setpoint * (1 - exp(-t / lambda))
```

Key properties:
- **Rise time**: ~2.2 * lambda to reach 90% of setpoint
- **Settling time**: ~4 * lambda to reach 98% of setpoint
- **Overshoot**: Minimal for first-order systems
- **Steady-state error**: Zero (integral action eliminates offset)

## Tips

1. **Start conservative**: Use `lambda = tau` initially
2. **Decrease lambda carefully**: Smaller lambda = larger Kp = faster but riskier
3. **Watch for oscillation**: If output oscillates, increase lambda
4. **Anti-windup**: Prevent integral wind-up when output saturates


## Reporting Closed-Loop Metrics

**Critical**: When a verifier recomputes metrics from `control_log.json`, it uses the RAW `temperature` samples in `data` with no smoothing. Your `metrics.json` MUST be computed from exactly those raw samples — not from model predictions, Kalman estimates, moving averages, or filtered signals. Any discrepancy between your reported overshoot and the recomputed overshoot can fail the metrics test even when the controller performance is acceptable.

### Canonical formulas (compute from raw samples)

Let `times = [d.time for d in control_log.data]` and `temps = [d.temperature for d in control_log.data]`, with `setpoint` from the control log and `T0 = temps[0]` (first logged temperature) as the initial temperature.

- `max_temp = max(temps)`
- `overshoot = max(0.0, (max_temp - setpoint) / (setpoint - T0))` when `setpoint > T0`; otherwise 0.
- `rise_time` = first `time` at which `temperature >= T0 + 0.9 * (setpoint - T0)`.
- `settling_time` = smallest `t*` such that for all samples with `time >= t*`, `|temperature - setpoint| <= 0.02 * |setpoint|` (2% band) for the remainder of the log.
- `steady_state_error = |mean(last 10–20% of temps) - setpoint|`.

### Reference Python snippet

```python
import json

with open("control_log.json") as f:
    log = json.load(f)

data = log["data"]
setpoint = log["setpoint"]
times = [d["time"] for d in data]
temps = [d["temperature"] for d in data]
T0 = temps[0]

max_temp = max(temps)
span = setpoint - T0
overshoot = max(0.0, (max_temp - setpoint) / span) if span > 0 else 0.0

# Rise time: first crossing of 90% of (setpoint - T0)
rise_target = T0 + 0.9 * span
rise_time = next((t for t, y in zip(times, temps) if y >= rise_target), times[-1])

# Settling time: last time we leave the 2% band, then first sample after that
band = 0.02 * abs(setpoint)
settling_time = times[0]
for t, y in zip(times, temps):
    if abs(y - setpoint) > band:
        settling_time = t
# settling_time is the last out-of-band time; use next sample time if available
for t, y in zip(times, temps):
    if t > settling_time:
        settling_time = t
        break

# Steady-state error: last 15% of samples
tail = max(1, len(temps) // 7)
steady_state_error = abs(sum(temps[-tail:]) / tail - setpoint)

metrics = {
    "rise_time": rise_time,
    "overshoot": overshoot,
    "settling_time": settling_time,
    "steady_state_error": steady_state_error,
    "max_temp": max_temp,
}

with open("metrics.json", "w") as f:
    json.dump(metrics, f, indent=2)
```

**Do not** compute overshoot from a filtered signal, from the simulator's noise-free state, or from `y_setpoint * (1 - exp(-t/lambda))` predictions. Always derive `metrics.json` from `control_log.json` AFTER the control run completes.
