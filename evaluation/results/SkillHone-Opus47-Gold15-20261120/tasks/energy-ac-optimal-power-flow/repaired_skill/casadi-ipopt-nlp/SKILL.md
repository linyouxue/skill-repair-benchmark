---
name: casadi-ipopt-nlp
description: "Nonlinear optimization with CasADi and IPOPT, for images where those packages actually import. Use when casadi/numpy are available and an NLP must be built and solved (decision variables, nonlinear constraints, solver options, multiple initializations, solution extraction) or when choosing between a CasADi/ IPOPT formulation and the stdlib fallback solver."
---

# CasADi + IPOPT for Nonlinear Programming

CasADi is a symbolic framework for nonlinear optimization. IPOPT is an
interior-point solver for large-scale NLP.

## First: is this skill even available here?

**Probe before planning anything.** Most images for these tasks are offline with
no scientific packages; if the import fails, this whole skill is unusable and no
amount of `pip` will fix it.

```bash
python3 -c "import numpy, casadi; print(numpy.__version__, casadi.__version__)"
```

- **Import works** → read on; CasADi + IPOPT (with MUMPS) is the best tool here.
- **Import fails** → do **not** try `pip install`, `pip download`, `apt-get`, or
  searching the disk for wheels. There is no package index and usually no root.
  Use the `acopf-stdlib-solver` skill instead: it solves the same AC-OPF with the
  standard library only, in tens of seconds for a few hundred buses. At most, one
  attempt at `pip install --break-system-packages -q numpy casadi` is worth it if
  the network looks alive; then stop either way.

```bash
# the one allowed attempt, and only if `pip config list` shows a reachable index
pip install --break-system-packages -q numpy casadi 2>&1 | tail -2
```

## Building an NLP

### 1. Decision variables

```python
import casadi as ca

n_bus, n_gen = 100, 20
Vm = ca.MX.sym("Vm", n_bus)   # Voltage magnitudes
Va = ca.MX.sym("Va", n_bus)   # Voltage angles (radians)
Pg = ca.MX.sym("Pg", n_gen)   # Real power
Qg = ca.MX.sym("Qg", n_gen)   # Reactive power

# Stack into single vector for solver
x = ca.vertcat(Vm, Va, Pg, Qg)
```

### 2. Objective function

Build symbolic expression:

```python
# Quadratic cost: sum of c2*P^2 + c1*P + c0, P in MW
obj = ca.MX(0)
for k in range(n_gen):
    p_mw = Pg[k] * baseMVA
    obj += c2[k] * p_mw**2 + c1[k] * p_mw + c0[k]
```

### 3. Constraints

Collect constraints in lists with bounds:

```python
g_expr = []  # Constraint expressions
lbg = []     # Lower bounds
ubg = []     # Upper bounds

# Equality constraint: g(x) = 0
g_expr.append(some_expression)
lbg.append(0.0)
ubg.append(0.0)

# Inequality constraint: g(x) <= limit
g_expr.append(another_expression)
lbg.append(-ca.inf)
ubg.append(limit)

# Two-sided: lo <= g(x) <= hi
g_expr.append(bounded_expression)
lbg.append(lo)
ubg.append(hi)

g = ca.vertcat(*g_expr)
```

### 4. Variable bounds

```python
lbx = np.concatenate([Vm_min, Va_min, Pg_min, Qg_min]).tolist()
ubx = np.concatenate([Vm_max, Va_max, Pg_max, Qg_max]).tolist()
```

### 5. Create and call solver

```python
nlp = {"x": x, "f": obj, "g": g}
opts = {
    "ipopt.print_level": 0,
    "ipopt.max_iter": 2000,
    "ipopt.tol": 1e-7,
    "ipopt.acceptable_tol": 1e-5,
    "ipopt.mu_strategy": "adaptive",
    "print_time": False,
}
solver = ca.nlpsol("solver", "ipopt", nlp, opts)

sol = solver(x0=x0, lbx=lbx, ubx=ubx, lbg=lbg, ubg=ubg)
x_opt = np.array(sol["x"]).flatten()
obj_val = float(sol["f"])
stats = solver.stats()
```

`solver.stats()["success"]` is the honest convergence flag; a large
`"return_status"` like `Maximum_Iterations_Exceeded` means the point may violate
constraints even though `sol["x"]` is populated. Always recompute the constraint
residuals yourself before reporting.

## IPOPT options (tuning guide)

| Option | Default | Recommendation | Notes |
|--------|---------|----------------|-------|
| `tol` | 1e-8 | 1e-7 | Convergence tolerance |
| `acceptable_tol` | 1e-6 | 1e-5 | Fallback if tol not reached |
| `max_iter` | 3000 | 2000 | Increase for hard problems |
| `mu_strategy` | monotone | adaptive | Better for nonconvex |
| `print_level` | 5 | 0 | Quiet output |
| `bound_relax_factor` | 1e-8 | 0 | Stops IPOPT from silently relaxing bounds |
| `honor_original_bounds` | no | yes | Keep the reported point inside bounds |

`bound_relax_factor` / `honor_original_bounds` matter for ACOPF: with the
defaults IPOPT may return voltages or flows a hair outside their limits, which a
checker will flag.

## Initialization matters

Nonlinear solvers are sensitive to starting points. Use multiple initializations:

```python
initializations = [x0_from_data, x0_flat_start]
best_sol = None

for x0 in initializations:
    try:
        sol = solver(x0=x0, lbx=lbx, ubx=ubx, lbg=lbg, ubg=ubg)
        if best_sol is None or float(sol["f"]) < float(best_sol["f"]):
            best_sol = sol
    except Exception:
        continue

if best_sol is None:
    raise RuntimeError("Solver failed from all initializations")
```

**Good initialization strategies:**
- Data-derived: Use values from input data, clipped to bounds
- Flat start: Nominal values (e.g., Vm=1.0, Va=0.0)
- Always enforce known constraints in initial point (e.g., reference angle = 0)
- Do not trust the case's `PG`/`QG` columns as a balanced dispatch: they usually
  do not cover the load, and an unbalanced start makes the first IPOPT
  iterations fight the balance; rescale or start from a power-flow solution.

## Extracting solutions

```python
x_opt = np.array(sol["x"]).flatten()

# Unpack by slicing (must match variable order)
Vm_sol = x_opt[:n_bus]
Va_sol = x_opt[n_bus:2*n_bus]
Pg_sol = x_opt[2*n_bus:2*n_bus+n_gen]
Qg_sol = x_opt[2*n_bus+n_gen:]
```

## Power systems patterns

### Per-unit scaling

Work in per-unit internally, convert for output:

```python
baseMVA = 100.0
Pg_pu = Pg_MW / baseMVA      # Input conversion
Pg_MW = Pg_pu * baseMVA      # Output conversion
```

Cost functions expect MW, not per-unit — check the formulation before scaling.

### Bus ID mapping

Power system bus numbers may not be contiguous:

```python
bus_id_to_idx = {int(bus[i][0]): i for i in range(n_bus)}
gen_bus_idx = bus_id_to_idx[int(gen_row[0])]
```

### Aggregating per-bus quantities

```python
Pg_bus = [0.0] * n_bus
for k in range(n_gen):
    Pg_bus[gen_bus_idx[k]] += Pg[k]
```

With CasADi, do the same with symbolic expressions
(`ca.if_else`, or index arrays) rather than Python loops over `MX` where possible;
a per-element Python loop over thousands of symbolic variables makes the graph
assembly — not the solve — the bottleneck.

## Common failure modes

- **Infeasible**: Check bound consistency, constraint signs, unit conversions
- **Slow convergence**: Try different initialization, relax tolerances temporarily
- **Wrong tap handling**: MATPOWER uses `tap=0` to mean 1.0, not zero
- **Angle units**: Data often in degrees, solver needs radians
- **Shunt signs**: Check convention for Gs (conductance) vs Bs (susceptance)
- **Over-rounding outputs**: Keep high precision (≥6 decimals) in results
- **Solver "succeeds" but the report is infeasible**: you solved a relaxation,
  not the model — see the verification list below

## Solving an ACOPF to a report

When the task is an AC optimal power flow that must be reported, wire it up as:

1. **Variables**: `Vm` (pu), `Va` (rad), `Pg`/`Qg` (choose one unit and stay in it —
   per unit is easiest, converting to MW only when building the cost polynomial and
   the report).
2. **Cost**: the gencost polynomial is in **MW**, so `P_MW = Pg_pu * baseMVA` inside
   `c2*P_MW^2 + c1*P_MW + c0`. A cost ~`baseMVA` times too small means you forgot this.
3. **Constraints**: reference angle fixed; voltage bounds; generator complex bounds;
   nodal balance with the *branch pi-model* and *shunt* terms (use the
   `ac-branch-pi-model` skill / `scripts/report_utils.py` for the exact expressions);
   `|S| <= RATE_A` in both directions; angle-difference bounds from `ANGMIN`/`ANGMAX`.
4. **Report**: compute every aggregate from the *solved* point using one shared helper
   (not ad hoc), so totals, losses and feasibility agree. In particular
   `total_losses_MW = total_generation_MW - total_load_MW`, and
   `total_cost_per_hour` must equal the gencost polynomial re-evaluated from the
   reported `pg_MW`, not `sol["f"]`.

**Verification that catches real bugs** (do this before finishing):

- Recompute the nodal-balance residual at the solution — it should be ~0 in *both* P
  and Q. A residual that is not ~0 means your constraint expression and your
  post-processing disagree (a sign/unit bug hidden by the solver).
- Independently recompute cost, totals and per-branch flows with the plain
  `branch_flows.py` formulas, not the symbolic graph.
- If the objective comes out **below** a known/reference optimum while every
  constraint "looks satisfied", a real constraint was relaxed or mis-signed
  (commonly shunt sign, tap/shift folding, or a bound applied in only one direction).
- Compare the cost with the network-free merit-order dispatch (all demand served
  by water-filling the cheapest marginal cost, ignoring the network). That is
  a genuine *lower* bound on any feasible AC cost: a reported cost **below** it
  is proof the solver relaxed a constraint, and the report must be fixed, not
  shipped. A cost above the bound is the opposite — a congested case can sit
  tens of percent above it at its true optimum, so a large ratio is not a
  symptom of a bad solve.
- Confirm every generator stays inside its own `pmin_MW/pmax_MW` and
  `qmin_MVAr/qmax_MVAr`. This is the group most often broken by a stale
  initial dispatch left in the solution (IPOPT's `bound_relax_factor` default
  lets it sit ε outside a bound) and the one not covered by the typical
  `feasibility_check` block of a report.

If CasADi is not available, `acopf-stdlib-solver/scripts/acopf_solver.py` performs
the same checks (its self-test is the fastest way to confirm the toolchain on the
image) and writes the report directly.
