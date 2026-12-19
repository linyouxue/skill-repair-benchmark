# Signal conditioning for high-gain feedback on noisy measurements

Read this chapter when LQR gains on a channel are large (say
`|K_ij| · σ_j` is on the order of the actuator excursion you want to
suppress) and measurement noise on that channel is a significant
fraction of the signal.

## The failure mode this chapter prevents

Observed: velocity measurement had `noise_std = 0.01` with
`v_ref ≈ 0.01` (signal-to-noise ~1). Initial LQR gave `K_v ≈ 570`;
raw multiplication pushed ~5.7 units of actuator noise every step,
producing 1–2 N tension oscillations well above the ±2 % tracking band.
Q/R retuning dropped `K_v` to ~100 but oscillations persisted. A
low-pass filter was tried once with a bad `alpha` and abandoned; a
Kalman filter was never considered; `v_ref` was available but never
used for residual-form control.

## Remedy 1 — residual-form control using provided references

If the simulator exposes `x_ref(t)` for the noisy channel, split the
control law into feedforward + residual feedback:

```python
# Generic residual-form MPC/LQR
# Branch A: reference available — strongly preferred
u_ff        = u_ref_from_model(x_ref)        # steady-state input at x_ref
residual    = x_meas - x_ref                 # small → noise dominates it
u_fb        = -K @ residual                  # large gain × small residual
u           = u_ff + u_fb

# Branch B: no reference available — fall through to Remedies 2/3
```

Why this works: without this split, `K` multiplies the full noisy
measurement `x_meas = x_ref + Δx + noise`, injecting `K·noise` into
`u`. In residual form, `K` still multiplies `K·noise`, but the
feedforward now carries the bulk of the control effort, so the overall
actuator command is dominated by `u_ff`, not by `K·noise`. Combined
with Remedy 2 or 3 the noise injection drops by another factor.

## Remedy 2 — low-pass filter the noisy channel, sweep alpha

A first-order IIR filter `x_filt[k] = α·x_filt[k-1] + (1-α)·x_meas[k]`
has cutoff `f_c ≈ (1-α) / (2π·dt)` and phase lag `τ ≈ α·dt / (1-α)`
near DC. You must sweep `α` — one bad choice does not disprove the
remedy.

```python
import numpy as np

def simulate_closed_loop(alpha, ...):
    """Run the full sim with LPF alpha and return summary stats."""
    # ... user-supplied
    return rms_tracking_error, peak_oscillation

alphas = np.linspace(0.0, 0.95, 20)            # sweep across a decade
results = [(a, *simulate_closed_loop(a)) for a in alphas]

for a, rms, peak in results:
    print(f"alpha={a:.2f}  rms={rms:.4f}  peak={peak:.4f}")

# Verification step: pick the alpha that minimises peak_oscillation
# subject to rms_tracking_error < spec. If no alpha satisfies both,
# the LPF alone is insufficient — proceed to Remedy 3 (Kalman).
best = min(results, key=lambda r: r[2])
if best[1] > rms_spec:
    print("LPF alone insufficient; design a Kalman filter (Remedy 3).")
```

## Remedy 3 — Kalman filter / Luenberger observer

When the LPF trade-off between phase lag and noise rejection is
unacceptable, use model knowledge to fuse measurement with prediction:

```python
# Discrete-time Kalman filter — generic shape
# Prediction
x_pred = A_d @ x_hat + B_d @ u_prev
P_pred = A_d @ P @ A_d.T + Q_proc

# Update (C selects measured channels)
S  = C @ P_pred @ C.T + R_meas
Kf = P_pred @ C.T @ np.linalg.inv(S)
x_hat = x_pred + Kf @ (y_meas - C @ x_pred)
P     = (np.eye(nx) - Kf @ C) @ P_pred

# Feed estimate (not raw measurement) to the controller
u = -K @ (x_hat - x_ref) + u_ff
```

Process-noise `Q_proc` and measurement-noise `R_meas` tuning rule:
- Set `R_meas` from the known sensor variance (`σ²` on each channel).
- Start `Q_proc = diag(small)` and increase on channels you don't trust
  the model to predict (unmodeled disturbances).
- Higher `R_meas / Q_proc` ratio → smoother estimate, more lag; lower
  ratio → tracks measurement faster, more noise.

## Verification and decision tree

```python
# After applying one remedy, check whether noise amplification is
# still the dominant residual error.
osc_amplitude = np.max(np.abs(y_last_window - y_ref_last_window))
gain_noise    = np.max(np.abs(K)) * sigma_meas

if osc_amplitude > 2.0 * gain_noise:
    # Residual error is NOT dominated by noise — look elsewhere
    # (model mismatch, horizon too short, integral windup).
    pass
elif osc_amplitude > tracking_spec:
    # Noise amplification still dominates and exceeds spec.
    # Corrective action: apply the next remedy in order (1 → 2 → 3).
    # Do NOT just shrink Q further; you'll lose tracking.
    raise RuntimeError("Apply next noise-conditioning remedy.")
else:
    # Within spec.
    pass
```

Decision order:
1. If `x_ref` is available but unused → apply Remedy 1 first (cheapest,
   usually largest effect).
2. If oscillations persist → add Remedy 2 (LPF) with a swept `alpha`.
3. If LPF phase lag degrades tracking below spec → replace LPF with
   Remedy 3 (Kalman) and feed `x_hat` to the controller.
