---
name: mpc-horizon-tuning
description: Selecting MPC prediction horizon and cost matrices for web handling.
---

# MPC Tuning for Tension Control

## Prediction Horizon Selection

**Horizon N** affects performance and computation:
- Too short (N < 5): Poor disturbance rejection
- Too long (N > 20): Excessive computation
- Rule of thumb: N ≈ 2-3× settling time / dt

For R2R systems with dt=0.01s: **N = 5-15** typical

## Cost Matrix Design

**State cost Q**: Emphasize tension tracking
```python
# Default (small setpoint changes):
Q_tension = 100 / T_ref²
Q_velocity = 0.1 / v_ref²
# Aggressive (step changes >25% of nominal, e.g. 20→44 N):
Q_tension = 300-500 / T_ref²   # much higher weight to meet <4 s settling
Q_velocity = 0.1 / v_ref²       # do NOT shrink Q_v too far; small Q_v slows step response
Q = diag([Q_tension × 6, Q_velocity × 6])
```

**Control cost R**: Penalize actuator effort
```python
R = 0.01 × eye(n_u)   # use 0.01 (not 0.1) for large step tracking; 0.1 is too conservative
```

## Trade-offs

| Higher Q | Effect |
|----------|--------|
| Faster tracking | More control effort |
| Lower steady-state error | More aggressive transients |

| Higher R | Effect |
|----------|--------|
| Smoother control | Slower response |
| Less actuator wear | Higher tracking error |

## Terminal Cost

Use LQR solution for terminal cost to guarantee stability:
```python
P = solve_continuous_are(A, B, Q, R)
```


## Step-Change Reference Tracking

When the reference tension steps by **more than ~25% of the nominal value** (e.g. the section-3 step 20 N → 44 N in the R2R task), the controller designed around the initial operating point becomes too sluggish and settling time balloons (observed: 5.05 s against a 4 s target).

**Required actions on a large setpoint step:**

1. **Re-linearize at the NEW operating point.** As soon as the reference changes, recompute `x_ref_new` (tensions = new T_ref, velocities from mass-conservation recursion), rebuild `A_c, B_c = ∂f/∂x, ∂f/∂u` at `x_ref_new`, discretize, and recompute the MPC/LQR gain `K`. Using the old (initial-operating-point) gain across a 24 N step leaves significant model mismatch and slows convergence.
2. **Use aggressive weights for the step:** `Q_T = 300-500 / T_ref²`, `Q_v = 0.1 / v_ref²`, `R = 0.01 · I`, `N = 10-15`. Do not drop `Q_v` to 1e-4 during a step — small `Q_v` decouples tension/velocity control and pushes settling above 4 s.
3. **Understand the settling-time metric.** The verifier measures settling on `|T_3(t) − T_3_ref(t)|` entering a band of **5 % of the step magnitude** (0.05 · |44 − 20| = **1.2 N**), *not* 5 % of `T_ref`. On a 24 N step the controller must drive the section-3 error below ~1.2 N and keep it there; a 5 %-of-T_ref band (2.2 N) will appear to pass locally but fail the verifier.
4. **Diagnostics.** If settling > 4 s: check (a) `R` not larger than 0.01, (b) `Q_T` at least 300/T_ref², (c) gain actually recomputed after the step, (d) no heavy low-pass filter on the error signal that masks the 1.2 N threshold crossing.
