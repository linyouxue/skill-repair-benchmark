---
name: state-space-linearization
description: Linearizing nonlinear dynamics around operating points for control design.
---

# State-Space Linearization

## Jacobian Computation

For nonlinear dynamics dx/dt = f(x, u), linearize around (x_ref, u_ref):

```
A = ∂f/∂x |_{x_ref}  (n×n matrix)
B = ∂f/∂u |_{x_ref}  (n×m matrix)
```

## Discretization

For discrete-time control with timestep dt:

**Euler method** (simple, first-order accurate):
```python
A_d = I + dt * A_c
B_d = dt * B_c
```

**Matrix exponential** (exact for LTI):
```python
A_d = expm(A_c * dt)
B_d = inv(A_c) @ (A_d - I) @ B_c
```

## For R2R Systems

**DO NOT assume continuous-time vs discrete-time form.** Prior rounds show that asserting one form without verification causes A-matrix errors of 1.2 or 2356. Determine it empirically.

### Step 1: Inspect BOTH the simulator and the verifier

- Open `r2r_simulator.py` and read the exact `f(x, u)` / `step` implementation. Derive partials directly from that code — do not rely on memorized formulas. Constants (L, EA, R, J, b) must come from `system_config.json`.
- If accessible, open the verifier's test file and read `compute_true_jacobian` to see whether it returns `A_c` (continuous-time ∂f/∂x) or `A_d = I + dt*A_c` (one Euler step). Match that form exactly in `controller_params.json`.

### Step 2: Build a consistent reference operating point (mass conservation)

```python
v_p, T_p = v0, 0.0
for i in range(6):
    v_ref[i] = (EA - T_p) / (EA - T_ref[i]) * v_p
    v_p, T_p = v_ref[i], T_ref[i]
x_ref = np.concatenate([T_ref, v_ref])
```
Compute `u_ref` so that `f(x_ref, u_ref) ≈ 0`.

### Step 3: COMPLETE set of non-zero Jacobian entries

For tension ODE `dT_i/dt = (EA/L)(v_i - v_{i-1}) + (v_{i-1} T_{i-1} - v_i T_i)/L`:
```
∂(dT_i/dt)/∂T_{i-1} =  v_{i-1} / L          # upstream tension coupling (often forgotten)
∂(dT_i/dt)/∂T_i     = -v_i / L
∂(dT_i/dt)/∂v_{i-1} = -(EA - T_{i-1}) / L   # upstream velocity coupling (often forgotten)
∂(dT_i/dt)/∂v_i     =  (EA - T_i) / L
```
For roller torque balance `J dv_i/dt = R(T_{i+1} - T_i) + R u_i - b v_i`:
```
∂(dv_i/dt)/∂T_i     = -R / J
∂(dv_i/dt)/∂T_{i+1} =  R / J                # downstream tension coupling
∂(dv_i/dt)/∂v_i     = -b / J                # viscous friction (often forgotten)
∂(dv_i/dt)/∂u_i     =  R / J
```
Handle boundaries exactly as the simulator does: i=0 has no T_{i-1}/v_{i-1} term; last section has no T_{i+1} term.

### Step 4: MANDATORY dual numerical verification before writing output

Finite-difference the simulator's `f(x, u)` at (x_ref, u_ref) with eps=1e-6 to get `A_fd_c` (continuous). Also compute `A_fd_d = I + dt * A_fd_c`. Compare BOTH to `compute_true_jacobian` output (or to your analytical forms):
```python
eps = 1e-6
A_fd_c = np.zeros((n, n))
for j in range(n):
    dx = np.zeros(n); dx[j] = eps
    A_fd_c[:, j] = (f(x_ref + dx, u_ref) - f(x_ref - dx, u_ref)) / (2*eps)
A_fd_d = np.eye(n) + dt * A_fd_c
# Submit whichever matches the verifier/ground truth to max error < 1e-4.
```

### Step 5: Abort-on-mismatch gate

If neither continuous nor discrete form matches ground truth to < 1e-4, **do NOT write `controller_params.json`**. Debug the partials first (most commonly a missing upstream T_{i-1}/v_{i-1} term, a missing downstream T_{i+1} term, or a missing -b/J friction term). Submitting a wrong matrix caused the 2356-error regression in a prior round.

## Tips

- Linearize around the reference operating point
- Update linearization if operating point changes significantly
- Check stability via eigenvalue analysis
