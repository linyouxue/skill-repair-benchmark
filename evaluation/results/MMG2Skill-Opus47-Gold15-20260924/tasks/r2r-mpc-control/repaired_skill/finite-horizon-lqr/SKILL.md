---
name: finite-horizon-lqr
description: Solving finite-horizon LQR via dynamic programming for MPC.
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
## Recursion with Tracking Cost
Because the linearization is taken about the reference operating point, drive the
recursion on the **error state** e = x - x_ref, not on the absolute state. A raw
`x'Qx` cost on absolute states makes the controller fight the reference itself and
is a common cause of slow, under-damped settling after a step.
```python
e = x - x_ref                       # x_ref = [T_ref(6), v_ref(6)]
u = u_ref + finite_horizon_lqr(A, B, Q, R, N, e)
```
If the reference is constant, this is equivalent to commanding
`u = -K @ (x - x_ref) + u_ref`; the explicit `u_ref` feedforward is what removes
the standing offset that integral action would otherwise have to grind out.
## Reference Step Feedforward
When the reference itself steps (e.g. section-3 tension 20 N -> 44 N), add the
steady-state input increment that holds the new reference so the feedback loop
only has to correct the transient instead of driving the whole move:
```python
# Solve B_ss @ du_ss = -A_ss @ (x_ref_new - x_ref_old) for the DC gain
du_ff = np.linalg.lstsq(B, -(A - np.eye(nx)) @ dx_ref, rcond=None)[0]
```
Apply `du_ff` through a short ramp (over ~0.1-0.3 s) rather than as a single-step
kick; this is the cheapest way to cut settling time on cross-coupled web systems.
## MPC Application
At each timestep:
1. Measure current state x
2. Form the error state e = x - x_ref and add the reference feedforward
3. Solve finite-horizon LQR from e
4. Apply first control u_0
5. Repeat next timestep
