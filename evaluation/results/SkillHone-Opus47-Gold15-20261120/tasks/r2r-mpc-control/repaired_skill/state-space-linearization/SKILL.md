---
name: state-space-linearization
description: Linearizing nonlinear multi-section web/tape dynamics (or any first-principles model) into a discrete state-space model, including coupling terms, the affine term the Jacobian drops, operating-point handling, and the discretization that must match the plant's integrator.
---

# State-Space Linearization

## Purpose

Turn the simulator's nonlinear ODEs into the `(A_d, B_d, c_d)` triple an MPC/LQR
design needs. Most failures blamed on "bad tuning" are a wrong or incomplete
Jacobian, or a dropped constant term, so build this first and verify it before
touching gains.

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
∂(dT_i/dt)/∂T_i     = -v_i / L
∂(dT_i/dt)/∂T_{i-1} =  v_{i-1} / L          (i >= 1; T_0 is the boundary)
∂(dT_i/dt)/∂v_i     =  EA/L - T_i/L
∂(dT_i/dt)/∂v_{i-1} = -EA/L + T_{i-1}/L     (i >= 1)

# velocity rows
∂(dv_i/dt)/∂T_i     = -R^2/J
∂(dv_i/dt)/∂T_{i+1} =  R^2/J                (i <= n-2; T_n+1 is the boundary)
∂(dv_i/dt)/∂v_i     = -fb/J
∂(dv_i/dt)/∂u_i     =  R/J
```

The single-section partials are not enough: without `∂/∂T_{i-1}`,
`∂/∂v_{i-1}` and `∂/∂T_{i+1}` the linear model cannot describe how a change in
one section propagates to its neighbours, and the model is not controllable.

### Cross-check the analytic Jacobian against finite differences

Cheaper than debugging a controller built on a wrong `A`: evaluate the plant's
own derivative function at the operating point and difference it.

```python
A_n, B_n = numeric_jacobian(plant_derivative, x_op, u_op)
report = jacobian_report(plant_derivative, A_c, B_c, x_op, u_op,
                         tol=1e-5, raise_on_fail=True)
```

Reuse the simulator's own derivative routine (or a faithful transcription of it)
rather than re-deriving the equations from the docstring: the code is ground
truth, the docstring is a summary. A relative mismatch below `1e-5` means the
partials — including the coupling terms — are right; anything larger is a real
derivation error, not floating-point noise.

### Boundaries

Boundary terms are *constants*, not states, once linearized. If the plant uses a
fixed inlet speed and a zero tension past the last roller, that neighbour
contributes only through a constant term — it does not get its own column in
`A`. Substituting a constant where the plant substitutes a state is a common
source of an `A` that looks plausible but integrates differently from the
simulator.

### Verify the declared boundary against the code, not the docstring

Boundary values are the single most common place for a simulator and its
documentation to disagree, because the boundary is where the model meets the
outside world. Read the actual arithmetic in the integrator:

```python
boundary_used = sim.x_ref[6, sim.t_idx]   # what section 0 is integrated against
boundary_physics = sim.v0                 # the nominal line speed in the config
if not np.isclose(boundary_used, boundary_physics):
    print("boundary differs from the documented constant:",
          boundary_used, "vs", boundary_physics)
```

A mismatch of a fraction of a percent against a stiffness of order `1e3` is
already of order `0.1` per second of drift — hundreds of millinewtons per second
of accumulating error, and a steady offset that no gain tuning removes. Build
the Jacobian at the boundary the plant *actually* uses.

## 2. Carry the affine term

A plant is affine, not linear, whenever the dynamics contain something the
Jacobian treats as a constant: an inlet velocity the first section is integrated
against, a bias/gravity torque, a feed term. Then

```
f(x, u) = A_c x + B_c u + c,        c != 0
```

and dropping `c` puts a constant error into *every* prediction — typically one
that looks like "the model is fine but the first section always drifts".

```python
c   = affine_term(plant_derivative, A_c, B_c, x_op, u_op)   # f - A x - B u
A_d, B_d, c_d = discretize_euler_affine(A_c, B_c, c, dt)
```

**`c` is not `f(x_ref, u_ref)`.** The linear part already carries most of that
residual; what is missing is only the constant difference. Using `f(x_ref,u_ref)`
double-counts and is wrong by roughly the size of the linear term. If you
prefer to avoid the derivation entirely, read the term off one plant step:

```python
c_d = affine_term_from_step(A_d, B_d, x0, u0, x1_plant, dt)   # x1 - A_d x0 - B_d u0
```

Either way, verify with one step: `one_step_check(A_d, B_d, x0, u0, x1, c_d=c_d)`
should be at machine precision at the operating point, and second-order small
nearby. Without `c_d`, the same check is large — which is how you detect the
omission.

### Check the residual at the operating point too

```python
residual = plant_derivative(x_ref, u_ref)      # the plant's own f()
equilibrium_report(residual)                   # prints offending indices
```

If the reference is not an equilibrium, no amount of LQR/MPC tuning holds it
there in steady state. Feed the inconsistency into the design deliberately: use
the plant's actual boundary in the Jacobian and the affine term in the
predictor, then let a small, properly signed integral term absorb what is left
(`integral-action-design`).

### The Jacobian is constant if the plant is bilinear in `(state, state)`

Terms like `v_{i-1}*T_{i-1}` make the model bilinear, so the Jacobian entries are
*numbers* evaluated at the operating point, not functions of the current state.
Recomputing it each step is unnecessary unless the plant has stronger
nonlinearity; linearize once at the reference point and say so explicitly.

## 3. Linearize at the operating point the controller actually tracks

- If the controller applies `u = u_ref + δu` with `δu = -K δx`, the
  linearization point and the reference must be the *same* point, otherwise
  `u_ref` no longer cancels the plant's equilibrium and a bias appears.
- A setpoint that changes during the run (a step, a roller change, a new target)
  does not require re-linearizing, but it does require feeding the *current*
  reference into both `δx = x - x_ref(t)` and `u_ref(t)`.
- If the plant exposes `get_reference(t)` / `compute_u_ref(x_ref)` helpers, use
  them, but confirm the reference they produce is an equilibrium of the plant's
  own derivative under the boundary the plant really uses. The helper is ground
  truth only to the extent that its assumptions match the integrator.

## 4. Discretization must match the plant's integrator

The discrete model exists to predict what the plant will do at the next sample.
Get that mapping exactly, not merely accurately.

If the simulator integrates with forward Euler (`x_{k+1} = x_k + dt*f(x_k,u_k)`),
the model it follows is

```
A = I + dt * A_c
B = dt * B_c
c = dt * c_c
```

and that — not a matrix exponential — is the matching discretization. `expm` is
a more accurate approximation of the *continuous* system, but it disagrees with
an Euler plant at first order, and an MPC that plans on `expm` dynamics while
the plant runs Euler dynamics carries a systematic model-plant mismatch. That
mismatch shows up later as steady-state offset no cost matrix removes.

Use `expm` only when the plant uses exponential/ZOH integration. When in doubt,
identify the integrator by running the plant one step from a known state:

```python
name, (A_best, B_best) = select_discretization(
    {"euler": (A_e, B_e), "zoh": (A_z, B_z)}, x0, u0, plant_step, c_d=c_d)
```

The variant with the smaller error is the one to design on; this costs one
simulation step and settles the question. If *no* candidate gets close, suspect
the Jacobian or a missing affine term rather than the discretization.

## 5. Sanity checks before handing the model to the controller

```python
info = check_model(A_d, B_d)          # shapes, finiteness, stability, rank
assert info["controllability_rank"] == info["nx"]
```

- `rank < nx` means the Jacobian is missing coupling terms (usually the
  neighbour derivatives in step 1) — fix the model rather than adding more `Q`.
- `max|eig(A_d)| > 1` means the linearization is at a bad point or a sign is
  wrong; know why before designing on it.

## 6. Emit the matrices in the required layout

State ordering is a contract with everything downstream. Use one order
everywhere — tensions first, then velocities is the usual convention — and use
it for `A`, `B`, `Q`, `R`, `K`, the logged state and the log's `references`
field alike. A transposed or re-ordered `Q` silently weights the wrong
physically-scaled quantity, and a `references` field that lists only tensions
will disagree with a `K` sized for the full state.

`scripts/linearize_model.py` implements steps 1–5 as reusable helpers:
`discretize_euler`, `discretize_zoh`, `numeric_jacobian`, `jacobian_report`,
`affine_term`, `discretize_euler_affine`, `affine_term_from_step`,
`one_step_check`, `select_discretization`, `check_model`,
`equilibrium_report` and `boundary_mismatch`.
