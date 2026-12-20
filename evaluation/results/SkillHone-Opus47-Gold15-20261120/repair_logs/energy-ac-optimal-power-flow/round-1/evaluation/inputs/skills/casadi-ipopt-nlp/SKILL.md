---
name: casadi-ipopt-nlp
description: "Nonlinear optimization with CasADi and IPOPT solver. Use when building and solving NLP problems: defining symbolic variables, adding nonlinear constraints, setting solver options, handling multiple initializations, and extracting solutions. Covers power systems optimization patterns including per-unit scaling and complex number formulations."
---

# CasADi + IPOPT for Nonlinear Programming

CasADi is a symbolic framework for nonlinear optimization. IPOPT is an interior-point solver for large-scale NLP.

## Quick start (Linux)

Many managed images are externally managed (PEP 668) and have **no `sudo`/`apt`**.
Prefer a plain `pip` install and, if it is refused, fall back in this order:

```bash
# 1) plain (works when not externally managed)
pip install -q numpy==1.26.4 casadi==3.6.7

# 2) if PEP 668 refuses ("externally-managed-environment"), overwrite the guard:
pip install --break-system-packages -q numpy==1.26.4 casadi==3.6.7

# 3) only if a native lib is missing AND you have root/apt:
#    apt-get update -qq && apt-get install -y -qq libgfortran5
```

Do not attempt `sudo apt-get ...` — `sudo` is frequently absent and the command
fails outright. Verify with `python3 -c "import casadi, numpy; print(casadi.__version__, numpy.__version__)"`
before building the NLP. CasADi ships its own IPOPT/MUMPS, so no system IPOPT is required.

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
# Quadratic cost: sum of c2*P^2 + c1*P + c0
obj = ca.MX(0)
for k in range(n_gen):
    obj += c2[k] * Pg[k]**2 + c1[k] * Pg[k] + c0[k]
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
# Stack bounds matching variable order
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
```

## IPOPT options (tuning guide)

| Option | Default | Recommendation | Notes |
|--------|---------|----------------|-------|
| `tol` | 1e-8 | 1e-7 | Convergence tolerance |
| `acceptable_tol` | 1e-6 | 1e-5 | Fallback if tol not reached |
| `max_iter` | 3000 | 2000 | Increase for hard problems |
| `mu_strategy` | monotone | adaptive | Better for nonconvex |
| `print_level` | 5 | 0 | Quiet output |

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

Cost functions often expect MW, not per-unit - check the formulation.

### Bus ID mapping

Power system bus numbers may not be contiguous:

```python
bus_id_to_idx = {int(bus[i, 0]): i for i in range(n_bus)}
gen_bus_idx = bus_id_to_idx[int(gen_row[0])]
```

### Aggregating per-bus quantities

```python
Pg_bus = [ca.MX(0) for _ in range(n_bus)]
for k in range(n_gen):
    bus_idx = gen_bus_idx[k]
    Pg_bus[bus_idx] += Pg[k]
```

## Common failure modes

- **Infeasible**: Check bound consistency, constraint signs, unit conversions
- **Slow convergence**: Try different initialization, relax tolerances temporarily
- **Wrong tap handling**: MATPOWER uses `tap=0` to mean 1.0, not zero
- **Angle units**: Data often in degrees, solver needs radians
- **Shunt signs**: Check convention for Gs (conductance) vs Bs (susceptance)
- **Over-rounding outputs**: Keep high precision (≥6 decimals) in results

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
   `total_losses_MW = total_generation_MW - total_load_MW`.

**Verification that catches real bugs** (do this before finishing):

- Recompute the nodal-balance residual at the solution — it should be ~0 in *both* P
  and Q. A residual that is not ~0 means your constraint expression and your
  post-processing disagree (a sign/unit bug hidden by the solver).
- Independently recompute cost, totals and per-branch flows with the plain
  `branch_flows.py` formulas, not the symbolic graph.
- If the objective comes out **below** a known/reference optimum while every
  constraint "looks satisfied", a real constraint was relaxed or mis-signed
  (commonly shunt sign, tap/shift folding, or a bound applied in only one direction).
