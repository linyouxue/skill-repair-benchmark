---
name: state-space-linearization
description: Linearizing nonlinear multi-section web/tape dynamics (or any first-principles model) into a discrete state-space model, including the coupling terms, operating-point handling, and discretization that must match the plant's integrator.
---

# State-Space Linearization

## Purpose

Turn the simulator's nonlinear ODEs into the `(A_d, B_d)` pair an MPC/LQR
design needs. Most failures blamed on "bad tuning" are actually a wrong or
incomplete Jacobian, so build this first and verify it before touching gains.

## 1. Write the full Jacobian, including neighbour coupling

Do not linearize one section in isolation. In a serial web line every section
sits between its neighbours, and the off-diagonal blocks carry most of the
controllability.

For dynamics of the general form

```
dT_i/dt = (EA/L)*(v_i - v_{i-1}) + (1/L)*(v_{i-1}*T_{i-1} - v_i*T_i)
dv_i/dt = (R^2/J)*(T_{i+1} - T_i) + (R/J)*u_i - (fb/J)*v_i
```

the partial derivatives at a point `(T*, v*, u*)` are:

```
# tension rows
∂(dT_i/dt)/∂T_i   = -v_i / L
∂(dT_i/dt)/∂T_{i-1} =  v_{i-1} / L          (i >= 1; T_0 is the boundary)
∂(dT_i/dt)/∂v_i   =  EA/L - T_i/L
∂(dT_i/dt)/∂v_{i-1} = -EA/L + T_{i-1}/L     (i >= 1)

# velocity rows
∂(dv_i/dt)/∂T_i   = -R^2/J
∂(dv_i/dt)/∂T_{i+1} =  R^2/J                (i <= n-2; T_n+1 is the boundary)
∂(dv_i/dt)/∂v_i   = -fb/J
∂(dv_i/dt)/∂u_i   =  R/J
```

The single-section partials (`∂/∂T_i`, `∂/∂v_i`, `∂/∂u_i`) are not enough:
without `∂/∂T_{i-1}`, `∂/∂v_{i-1}` and `∂/∂T_{i+1}` the linear model cannot
describe how a change in one section propagates to its neighbours.

### Boundaries

Boundary terms are *constants*, not states, once linearized. If the plant uses
a fixed inlet speed `v0` and a zero tension past the last roller, then that
neighbour contributes only through its (possibly non-zero) derivative — it does
not get its own column in `A`. Substituting a constant where the plant
substitutes a state is a common source of an `A` that looks plausible but
integrates differently from the simulator.

### Verify the declared boundary against the code, not the docstring

Boundary values are the single most common place for a simulator and its
documentation to disagree, because the boundary is where the model meets the
outside world. Read the actual arithmetic in the integrator rather than trusting
a symbol name:

```python
# what the plant really uses as the upstream velocity for section 0
boundary_used = sim.x_ref[6, sim.t_idx]   # e.g. a *reference* velocity
boundary_physics = sim.v0                 # e.g. the nominal line speed
if not np.isclose(boundary_used, boundary_physics):
    print("boundary differs from the documented constant:",
          boundary_used, "vs", boundary_physics)
```

When they differ, the consequences are real and measurable:

- A constant drift appears in the first section even with the plant's own
  equilibrium input applied: roughly `(EA/L) * (boundary_used - boundary_physics)`
  per second. A boundary excess of order `1e-4` against a stiffness of order
  `1e3` is already ~`1e-1` per second of drift, i.e. hundreds of millinewtons
  per second of accumulating error.
- The linear model built at the *documented* boundary then has a large residual
  at the reference point; built at the *actual* boundary it is consistent.

**Check the residual at the operating point before designing the controller:**

```python
residual = plant_derivative(x_ref, u_ref)      # the plant's own f()
if np.max(np.abs(residual)) > 1e-6:
    print("reference point is NOT an equilibrium:", residual)
```

If the reference point is not an equilibrium, no amount of LQR/MPC tuning will
hold it there in steady state, and a naive PI integrator will fight the
inconsistency rather than track the setpoint. Feed the inconsistency into the
design deliberately (use the plant's actual boundary in the Jacobian, and let
a small, properly-signed integral term absorb the residual) instead of
discovering it later as an unexplained steady-state error.

### The Jacobian is constant if the plant is bilinear in `(state, state)`

Terms like `v_{i-1}*T_{i-1}` make the model bilinear, so the Jacobian entries
above are *numbers* evaluated at the operating point, not functions of the
current state. Recomputing the Jacobian each step is therefore unnecessary
unless the plant itself has stronger nonlinearity; linearize once at the
reference point and say so explicitly.

## 2. Linearize at the operating point the controller actually tracks

Which point matters:

- If the controller is driven by `u = u_ref + δu` with `δu = -K δx`, the
  linearization point and the reference must be the *same* point, otherwise
  `u_ref` no longer cancels the plant's equilibrium and you get a bias.
- A setpoint that changes during the run (a step, a roller change, a new
  target) does not require re-linearizing, but it does require feeding the
  *current* reference into both `δx = x - x_ref(t)` and `u_ref(t)`.

Verify the operating point reproduces equilibrium before going further:

```python
# residual of f(x*, u*) must be ~0
resid = f(x_ref, u_ref)
assert np.max(np.abs(resid)) < 1e-8, resid
```

If the plant exposes a `get_reference(t_idx)` / `compute_u_ref(x_ref)` helper,
use it rather than re-deriving `u_ref`; the helper is the ground truth the
simulator itself uses.

## 3. Discretization must match the plant's integrator

The discrete model exists to predict what the plant will do at the next sample.
Get that mapping exactly, not merely accurately.

If the simulator integrates with forward Euler (`x_{k+1} = x_k + dt*f(x_k,u_k)`),
then the model it actually follows is

```
A = I + dt * A_c
B = dt * B_c
```

and that — not a matrix exponential — is the matching discretization.
`expm` is a more accurate approximation of the *continuous* system, but it
disagrees with a Euler plant at the first order, and an MPC that plans on
`expm` dynamics while the plant runs Euler dynamics carries a systematic
model-plant mismatch. That mismatch shows up later as steady-state offset that
no cost-matrix tuning removes.

```python
A_d = np.eye(nx) + dt * A_c
B_d = dt * B_c
```

Use `expm` only when the plant uses exponential/ZOH integration. When in
doubt, identify the integrator by running the plant one step from a known
state and comparing:

```python
# one-step prediction check against the actual simulator
x1_plant = plant_step(x0, u0)          # no noise
for name, (A, B) in {"euler": (A_e, B_e), "zoh": (A_z, B_z)}.items():
    x1_pred = A @ x0 + B @ u0
    print(name, "max err:", np.max(np.abs(x1_pred - x1_plant)))
```

The variant with the smaller error is the one to design on. This check costs
one simulation step and settles the question.

## 4. Sanity checks before handing the model to the controller

```python
nx, nu = A_c.shape[0], B_c.shape[1]
assert A_d.shape == (nx, nx) and B_d.shape == (nx, nu)
assert np.all(np.isfinite(A_d)) and np.all(np.isfinite(B_d))

# open-loop stability of the linear model
ev = np.linalg.eigvals(A_d)
assert np.max(np.abs(ev)) < 1.0 + 1e-9, ev      # or know why it is not

# every input must move the output of interest
ctrb = np.hstack([np.linalg.matrix_power(A_d, k) @ B_d for k in range(nx)])
assert np.linalg.matrix_rank(ctrb) == nx, "model not fully controllable"
```

If `rank < nx`, the Jacobian is missing coupling terms (usually the neighbour
derivatives in step 1) — fix the model rather than adding more `Q`.

## 5. Emit the matrices in the required layout

State ordering is a contract with everything downstream. Use one order
everywhere — tensions first, then velocities is the usual convention — and use
it for `A`, `B`, `Q`, `R`, `K`, the logged state and the log's `references`
field alike. A transposed or re-ordered `Q` silently weights the wrong
physically-scaled quantity.

`scripts/linearize_model.py` implements steps 1–4 as a reusable helper
(`build_jacobians`, `discretize`, `one_step_check`) if you would rather import
than retype.
