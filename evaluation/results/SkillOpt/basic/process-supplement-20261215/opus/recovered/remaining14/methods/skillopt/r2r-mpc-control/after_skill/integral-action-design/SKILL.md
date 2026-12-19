---
name: integral-action-design
description: Adding integral action to MPC for offset-free tension tracking.
---

# Integral Action for Offset-Free Control

## Why Integral Action?

MPC with model mismatch may have steady-state error. Integral action eliminates offset by accumulating error over time.

## Implementation

```python
u_I = gamma * u_I - c_I * dt * (T - T_ref)
u_total = u_mpc + u_I
```

Where:
- u_I: Integral control term
- gamma: Decay factor (0.9-0.99)
- c_I: Integral gain (0.1-0.5 for web systems)
- dt: Timestep

## Tuning Guidelines

**Integral gain c_I**:
- Too low: Slow offset correction
- Too high: Oscillations, instability, adds transient lag
- Start with 0.1-0.3 for mild offset trim
- **For fast-settling tasks (settling_time < 4s), prefer c_I ≤ 0.1.** Large c_I (e.g. 0.25) causes integral-induced lag that pushes settling time well past target (observed: c_I=0.25 → 5.05 s settling). The LQR with correctly re-linearized A, B handles primary tracking authority; view integral action as offset trim only, and tune it after the LQR already achieves fast transient response.

**Decay factor gamma**:
- gamma = 1.0: Pure integral (may wind up)
- gamma < 1.0: Leaky integrator (safer)
- Typical: 0.9-0.99
- **For fast-settling tasks, prefer gamma ≈ 0.95** rather than 0.98-0.99; stronger decay prevents stale integral state from dragging the transient.

## Anti-Windup

Limit integral term to prevent windup during saturation:
```python
u_I = np.clip(u_I, -max_integral, max_integral)
```

## For R2R Systems

Apply integral action per tension section:
```python
for i in range(num_sections):
    u_I[i] = gamma * u_I[i] - c_I * dt * (T[i] - T_ref[i])
```


## Reset on Reference Step Changes (CRITICAL)

When a reference step is detected (e.g. T_ref changes at t=0.5s), **reset u_I to zero for that section** before applying the new reference. Otherwise, integral state accumulated against the old setpoint fights the LQR during the transient and adds large settling lag.

```python
# Detect reference step and reset integrator per section
if np.any(np.abs(T_ref_new - T_ref_prev) > 1e-6):
    for i in range(num_sections):
        if abs(T_ref_new[i] - T_ref_prev[i]) > 1e-6:
            u_I[i] = 0.0
    T_ref_prev = T_ref_new.copy()
```

Rationale: the LQR re-linearized at the new operating point already supplies the correct feed-forward and transient response. The integrator should only re-engage *after* the transient, to trim residual steady-state offset — not drive the step.
