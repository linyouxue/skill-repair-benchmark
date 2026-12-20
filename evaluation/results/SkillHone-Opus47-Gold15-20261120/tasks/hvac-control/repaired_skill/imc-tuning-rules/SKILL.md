---
name: imc-tuning-rules
description: Calculate PI/PID controller gains using Internal Model Control (IMC) tuning rules for first-order systems, and choose lambda from the required closed-loop performance targets including actuator saturation.
---

# IMC Tuning Rules for PI/PID Controllers

## Overview

Internal Model Control (IMC) is a systematic method for tuning PI/PID controllers based
on a process model. Once you've identified system parameters (K and tau), IMC provides
controller gains. The tuning parameter lambda sets the closed-loop speed.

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

The IMC-tuned PI controller gains for `C(s) = Kp (1 + 1/(tau_I s))` are:

```
Kp = tau / (K * lambda)
tau_I = tau          ->   Ki = Kp / tau = 1 / (K * lambda)
Kd = 0  (derivative not needed for first-order systems)
```

Where:
- `Kp` = Proportional gain
- `Ki` = Integral gain on the integrated error (units: 1/time)
- `Kd` = Derivative gain (zero for first-order)
- `lambda` = Desired closed-loop time constant (tuning parameter)

**Check the units of your regulation law before using these numbers.** The rule above
assumes `u = Kp*e + Ki*∫e dt`. If your controller instead uses
`u = Kp*(e + (1/tau_I)∫e dt)`, the integral path differs by a factor of `Kp`; and if it
uses `u = Kp*e + Ki*sum(e*dt)` (accumulated sum rather than a running integral), `dt` must
match. Getting this wrong turns a stable loop into a sluggish or oscillating one, and it
is invisible in the final numbers unless you check the resulting closed-loop time
constant.

## Choosing Lambda (λ)

Lambda controls the trade-off between speed and robustness:

| Lambda | Behavior |
|--------|----------|
| `lambda = 0.1 * tau` | Very aggressive, fast but sensitive to model error; usually saturates the actuator |
| `lambda = 0.5 * tau` | Aggressive, good for accurate models |
| `lambda = 1.0 * tau` | Moderate, balanced speed and robustness |
| `lambda = 2.0 * tau` | Conservative, robust to model uncertainty; may be too slow for tight settling targets |

### Work backwards from the performance requirements

Do not pick a "recommended" lambda by default. Requirements are usually phrased as
settling time, overshoot and steady-state error limits; invert them.

For a first-order closed loop driven by a setpoint step, with closed-loop time
constant `lambda`:

```
90 % rise time      t_r(10-90) ≈ 2.2 * lambda
2 % settling time   t_s        ≈ 4.0 * lambda     (last exit from the band)
peak               ≈ setpoint (no overshoot on a first-order process)
```

So:

```
lambda_max ≈ required_settling_time / 4
lambda_max ≈ required_rise_time / 2.2
lambda = min(those) with margin     # e.g. 0.7x, to allow for model error
```

Then check the model-error and saturation costs of shrinking lambda (next section) and
back off if either is severe. If the resulting lambda is smaller than the actuator
saturation can support, the loop is rate/saturation limited and no amount of lambda
reduction will hit the target — fix the operating point, not the gain.

### Check for actuator saturation up front

The first control action (ideal, unsaturated) is:

```
u_first = Kp * e_0 = (tau / (K*lambda)) * (setpoint - y_0)
```

If `u_first > out_max`, the loop starts saturated and behaves like "maximum power until
the error shrinks", regardless of tuning. That is sometimes acceptable (fast heating,
then regulation), but it means:

- the response is dominated by plant dynamics, not lambda, until the output desaturates;
- the integrator will wind up unless anti-windup is in place
  (see `control-loop-implementation`);
- overshoot becomes likely unless the proportional band brings the loop off saturation
  with margin: desaturation happens near `e ≈ out_max/Kp` — check that this error band is
  a small fraction of the initial error.

Compute and record `u_first`, `out_max/Kp` and the initial error before running. For
example, with `Kp = 20 %/°C` and a 4 °C initial error, the ideal first output is 80 %,
and the loop leaves saturation once the error falls below ~5 °C — fine. With
`Kp = 60 %/°C`, the first output is 240 % (saturated), and the loop is saturated until
the error falls below ~1.7 °C; that is a saturation-driven trajectory and should be
documented and, ideally, avoided.

When the first action saturates, the settling time is no longer `4*lambda`: the plant
must first travel the initial error at full output, which takes about

```
t_full ≈ -tau * ln(1 - (setpoint - y_0) / (K * out_max))
```

so the achievable settling time is roughly `t_full + a few * lambda`. Use this to decide
whether the target is even reachable with the available actuator authority before
blaming the gains.

Also check the steady-state input required to hold the setpoint:

```
u_ss = (setpoint - y_ambient) / K
```

If `u_ss` is close to `out_max`, there is little control authority left and the integral
term must supply most of it; if it exceeds `out_max`, the setpoint is unreachable and no
tuning will help.

## Implementation

```python
def calculate_imc_gains(K, tau, lambda_cl):
    """
    IMC-tuned PI gains for a first-order process, law u = Kp*e + Ki*∫e dt.

    Args:
        K: Process gain (output units per input unit)
        tau: Time constant (s)
        lambda_cl: Desired closed-loop time constant (s), > 0

    Returns:
        dict with Kp, Ki, Kd, lambda
    """
    assert K > 0 and tau > 0 and lambda_cl > 0
    Kp = tau / (K * lambda_cl)
    Ki = 1.0 / (K * lambda_cl)       # = Kp / tau
    return {"Kp": Kp, "Ki": Ki, "Kd": 0.0, "lambda": lambda_cl}


def lambda_from_targets(t_settle=None, t_rise=None, factor=0.7):
    """Largest lambda that still meets the time targets, with margin."""
    candidates = []
    if t_settle is not None:
        candidates.append(t_settle / 4.0)
    if t_rise is not None:
        candidates.append(t_rise / 2.2)
    return factor * min(candidates)
```

Record `lambda` in the gains artifact alongside `Kp, Ki, Kd`; it is the design parameter
that lets a reviewer check that the numbers add up.

## PI Controller Implementation

```python
class PIController:
    def __init__(self, Kp, Ki, setpoint, out_min=0.0, out_max=100.0):
        self.Kp = Kp
        self.Ki = Ki
        self.setpoint = setpoint
        self.out_min = out_min
        self.out_max = out_max
        self.integral = 0.0

    def compute(self, measurement, dt):
        """Compute control output with conditional anti-windup."""
        error = self.setpoint - measurement

        # tentative update, rejected if it would deepen saturation
        candidate = self.integral + error * dt
        raw = self.Kp * error + self.Ki * candidate
        if not ((raw > self.out_max and error > 0) or (raw < self.out_min and error < 0)):
            self.integral = candidate
            raw = self.Kp * error + self.Ki * self.integral

        return max(self.out_min, min(self.out_max, raw))
```

## Expected Closed-Loop Behavior

With IMC tuning and a perfect model, the closed loop behaves like a first-order lag of
time constant `lambda` relative to the setpoint *change*:

```
y(t) = y_0 + (setpoint - y_0) * (1 - exp(-t / lambda))
```

Key properties:
- **Rise time (10-90 %)**: ~2.2 * lambda
- **Settling time (2 % band)**: ~4 * lambda
- **Overshoot**: none from the model; any observed overshoot comes from saturation,
  anti-windup behaviour, sensor noise, or model error
- **Steady-state error**: zero in the model; in practice bounded by noise and the
  integral gain, not exactly zero

Use these relations as your *expectation* and check the measured closed-loop response
against them. A loop that settles far faster or far slower than ~4 lambda means the
gains, the integral convention, or the measurement chain is not what you think.

## Tips

1. **Choose lambda from the requirements**, not from the table; the table is about
   robustness trade-offs only.
2. **Decrease lambda carefully**: smaller lambda = larger Kp = faster but riskier and
   more likely to saturate.
3. **Watch for oscillation**: if the output oscillates at a period near the sampling
   interval rather than `lambda`, suspect noise amplification or a wrong `dt`, not a
   tuning problem.
4. **Anti-windup is mandatory** whenever `Kp * e_0` exceeds the output range.
5. **Report the design numbers**: the fitted `K, tau`, the chosen `lambda` and the rule
   used, so the result is auditable.
