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
Zero-order hold via `scipy.linalg.expm` on the augmented
`[[A_c, B_c], [0, 0]]` matrix gives the same B_d without a matrix inverse and is
preferable when A_c is near-singular (common with a velocity block near zero).
## For R2R Systems
The Jacobian depends on current tensions and velocities. Key partial derivatives:
```python
∂(dT_i/dt)/∂T_i = -v_i / L
∂(dT_i/dt)/∂v_i = EA/L - T_i/L
∂(dv_i/dt)/∂T_i = -R²/J
∂(dv_i/dt)/∂u_i = R/J
```
## Tips
- Linearize around the reference operating point (the initial one from
  `system_config.json`), and keep the same A, B for the whole run. Report them as
  the 12x12 and 12x6 matrices in `controller_params.json` in the orientation the
  recursion expects: A is applied as `x_{k+1} = A x_k + B u_k`.
- Update linearization if operating point changes significantly
- Check stability via eigenvalue analysis
## Sanity Checks Before Tuning
- `A` has 12 rows and 12 columns, `B` has 12 rows and 6 columns — print the shapes
  and assert them before writing `controller_params.json`.
- Eigenvalues of `A_d`: any |λ| > 1 means the discretization or the sign of a
  partial derivative is wrong; fix that before touching Q/R.
- Verify the linear model tracks the simulator for one small step: apply a known
  du, compare Δx from the model to Δx from the simulator over a few timesteps.
  A model that is qualitatively wrong cannot be tuned out with weights.
