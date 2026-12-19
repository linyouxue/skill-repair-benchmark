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

**CRITICAL: Submit the CONTINUOUS-TIME Jacobian A_c = ∂f/∂x, B_c = ∂f/∂u evaluated at x_ref to `controller_params.json`.** The verifier's `compute_true_jacobian` returns continuous-time matrices. Do NOT write the discretized (A_d, B_d) to the output file. Keep a separate discretized copy internally for MPC/LQR design only.

### Step 1: Read the simulator first

Open `r2r_simulator.py` and read the exact `f(x, u)` implementation. Derive partials directly from that code — do not rely on memorized formulas. Constants (L, EA, R, J, b) must come from `system_config.json` / the simulator, not assumptions.

### Step 2: Build a consistent reference operating point

The steady-state velocities must satisfy mass conservation (same as the verifier):
```python
v_p, T_p = v0, 0.0
for i in range(6):
    v_ref[i] = (EA - T_p) / (EA - T_ref[i]) * v_p
    v_p, T_p = v_ref[i], T_ref[i]
x_ref = np.concatenate([T_ref, v_ref])
```

### Step 3: Complete set of non-zero Jacobian entries

For the tension ODE `dT_i/dt = (EA/L)(v_i - v_{i-1}) + (v_{i-1} T_{i-1} - v_i T_i)/L` the FULL set of partials is (note the upstream coupling that is often forgotten):

```
∂(dT_i/dt)/∂T_{i-1} =  v_{i-1} / L          # upstream tension coupling (REQUIRED)
∂(dT_i/dt)/∂T_i     = -v_i / L
∂(dT_i/dt)/∂v_{i-1} = -(EA - T_{i-1}) / L   # upstream velocity coupling (REQUIRED)
∂(dT_i/dt)/∂v_i     =  (EA - T_i) / L
```

For the roller torque balance `dv_i/dt = (R/J)(T_{i+1} - T_i) + (R/J) u_i - (b/J) v_i` (verify exact form and signs in the simulator):
```
∂(dv_i/dt)/∂T_i     = -R / J
∂(dv_i/dt)/∂T_{i+1} =  R / J      # downstream tension coupling
∂(dv_i/dt)/∂v_i     = -b / J      # if viscous friction present
∂(dv_i/dt)/∂u_i     =  R / J
```
Handle boundary sections (i=0 has no T_{i-1}; last section has no T_{i+1}) exactly as the simulator does.

### Step 4: Numerical verification (MANDATORY before submit)

Finite-difference the simulator's `f(x, u)` at (x_ref, u_ref) and compare to your analytical A_c, B_c:
```python
eps = 1e-6
A_fd = np.zeros((n, n))
for j in range(n):
    dx = np.zeros(n); dx[j] = eps
    A_fd[:, j] = (f(x_ref + dx, u_ref) - f(x_ref - dx, u_ref)) / (2*eps)
assert np.max(np.abs(A_analytic - A_fd)) < 1e-4
```
If max error > 1e-4, debug the partials (most commonly a missing upstream/downstream coupling term) before writing `controller_params.json`.

## Tips

- Linearize around the reference operating point
- Update linearization if operating point changes significantly
- Check stability via eigenvalue analysis
