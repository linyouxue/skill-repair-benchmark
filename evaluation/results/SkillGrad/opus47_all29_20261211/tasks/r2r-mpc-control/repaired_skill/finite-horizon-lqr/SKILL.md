---
name: finite-horizon-lqr
description: Solving finite-horizon LQR via dynamic programming for MPC, and conditioning noisy measurements before high-gain feedback.
---

# Finite-Horizon LQR for MPC

## Problem Formulation

Minimize cost over horizon N:
```
J = Σ(k=0 to N-1) [x'Qx + u'Ru] + x_N' P x_N
```

## Backward Riccati Recursion

Initialize: P_N = Q (or LQR solution for stability)

For k = N-1 down to 0:
```python
K_k = inv(R + B'P_{k+1}B) @ B'P_{k+1}A
P_k = Q + A'P_{k+1}(A - B @ K_k)
```

## Forward Simulation

Starting from x_0:
```python
u_k = -K_k @ x_k
x_{k+1} = A @ x_k + B @ u_k
```

## Python Implementation

```python
def finite_horizon_lqr(A, B, Q, R, N, x0):
    nx, nu = A.shape[0], B.shape[1]
    K = np.zeros((nu, nx, N))
    P = Q.copy()

    # Backward pass
    for k in range(N-1, -1, -1):
        K[:,:,k] = np.linalg.solve(R + B.T @ P @ B, B.T @ P @ A)
        P = Q + A.T @ P @ (A - B @ K[:,:,k])

    # Return first control
    return -K[:,:,0] @ x0
```

## MPC Application

At each timestep:
1. Measure current state x
2. Solve finite-horizon LQR from x
3. Apply first control u_0
4. Repeat next timestep

## Conditioning noisy measurements before feedback

When a measured channel has noise `σ` comparable to its signal and the
corresponding LQR gain entry `K_ij` is large, the controller injects
`K_ij·σ` of effort into the actuator every step. Symptom: persistent
small oscillations that survive after the transient, scaling with
`K·σ`. Reducing Q on that channel (or raising R) lowers `K_ij` but
trades tracking for noise rejection — usually not enough on its own.

Address in this order, do not stop at step 1:

1. **Residual/feedforward form.** If the simulator exposes a reference
   trajectory for the noisy channel (e.g. `v_ref`), feed only the
   residual `x_meas - x_ref` through the gain; add the known
   feedforward separately. The large gain then multiplies a small
   residual, not the full noisy measurement.
2. **Low-pass filter the channel, sweep the time constant.** Do not
   abandon the filter after one `alpha`; sweep across at least a
   decade and plot noise-rejection vs phase-lag trade-off.
3. **State estimator (Kalman filter).** Fuse the noisy measurement
   with the model prediction so the feedback acts on the estimate
   `x_hat`, not the raw measurement.

```python
# Generic residual-form MPC step with first-order LPF on the noisy channel
x_meas_filt = alpha * x_meas_filt_prev + (1 - alpha) * x_meas
residual    = x_meas_filt - x_ref          # feed only the residual
u_fb        = -K @ residual                # small residual × large gain
u           = u_feedforward + u_fb         # known FF carries the bulk
```

Decision rule: before concluding "the controller is good enough",
confirm that the dominant residual oscillation cannot be reduced by
(1), (2), or (3). If `K·σ` on any channel exceeds the actuator
oscillation you observe divided by a safety factor of ~2, noise
amplification is the bottleneck and one of these remedies is required.

Read references/noise-conditioning.md when LQR gains are large on a
channel whose measurement noise is comparable to its signal, or when
post-transient oscillations persist after Q/R retuning. Skip when
measurement noise is negligible or when gains are already small.

## Common Pitfalls

- **Stopping at Q/R retuning when noise × gain is the bottleneck.**
  Gain reduction trades tracking for noise and often cannot meet both.
  Add residual-form control, LPF, or a Kalman filter.
- **Abandoning a low-pass filter after one bad `alpha`.** Sweep the
  time constant across a decade before concluding the filter doesn't
  help.
- **Ignoring simulator-provided reference signals.** If `*_ref` is
  available, feeding the controller the residual (not the absolute
  measurement) typically cuts noise injection by an order of magnitude.
