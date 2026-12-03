---
name: milp-solver-workflow
description: Use for formulating, solving, debugging, and validating mixed-integer linear optimization models with open-source solvers, including variable indexing, sparse constraints, linearized costs, solver limits, MIP gaps, incumbent extraction, numerical tolerances, and deterministic output reporting.
---

# MILP Solver Workflow

Use this skill for binary/integer decisions, linear constraints, and linear or piecewise-linear objectives. It is useful for time-expanded scheduling models with many repeated resource-period constraints.

This is a workflow and implementation guide, not a complete formulation for any one task.

## Workflow

1. Parse and normalize data into ordered arrays.
2. Define decision states before coding: status, transitions, continuous quantities, slacks, segments, tiers.
3. Build a deterministic variable map.
4. Add constraints family by family: bounds, linking, balance, time coupling, capacity/ramp limits, cost logic.
5. Solve with an available open-source MILP solver.
6. Extract a candidate solution, rounding binaries only if near integral.
7. Convert internal variables into the report convention.
8. Independently validate extracted arrays.
9. Recompute objective and summaries from extracted arrays.
10. Write final output only after validation passes.

## Variable Map Pattern

Use helper functions or dictionaries, not scattered index arithmetic.

```python
import numpy as np

INF = float("inf")
offset = {}
n = 0
lower, upper, integrality = [], [], []

def alloc(name, shape, lb=0.0, ub=float("inf"), integer=False):
    global n
    size = int(np.prod(shape))
    idx = np.arange(n, n + size).reshape(shape)
    offset[name] = idx
    lower.extend(np.broadcast_to(lb, shape).ravel())
    upper.extend(np.broadcast_to(ub, shape).ravel())
    integrality.extend([int(integer)] * size)
    n += size
    return idx

u = alloc("commitment", (G, T), lb=0, ub=1, integer=True)
start = alloc("startup", (G, T), lb=0, ub=1, integer=True)
dispatch = alloc("dispatch", (G, T), lb=0)
reserve = alloc("reserve", (G, T), lb=0)
```

Keep variable ownership obvious: type, resource, period, and optional segment/tier.

## Sparse Constraint Pattern

Use sparse rows for large time-expanded models:

```python
rows, cols, vals = [], [], []
lb, ub = [], []
row = 0

def add_row(terms, lo, hi):
    global row
    for j, a in terms:
        if not isinstance(j, (int, np.integer)) or not 0 <= j < n:
            raise IndexError(f"Invalid solver column: {j!r}")
        if a != 0:
            rows.append(row)
            cols.append(j)
            vals.append(float(a))
    lb.append(float(lo))
    ub.append(float(hi))
    row += 1
```

Use equality rows for conservation/linking and upper/lower bound rows for capacity, reserve, ramping, timing, and logic.

## Sign-Safe Encoding

Write the intended inequality first, then move variable terms to the left-hand side.

```python
# Intended: x + y <= cap * u - reduction * start
# Row form: x + y - cap*u + reduction*start <= 0
add_row(
    [(x, 1.0), (y, 1.0), (u, -cap), (start, reduction)],
    lo=-INF,
    hi=0.0,
)
```

Terms are **column indices only**. Keep initial constants out of the term list, including integer-valued constants that an index type check cannot distinguish from real columns. For example, use `u[0]-v[0]+w[0] = u_initial`; for later hours subtract column `u[t-1]` and use a zero right side. For ramp rows at hour 1, move the known previous MW to the right-hand side. Test the first row with a nonzero initial MW and with both initial states.

For non-obvious rows, test a tiny hand case. Example: set `u=1`, `start=1` and check the remaining capacity equals the intended startup capability; set `u=1`, `start=0` and check normal capacity returns.

## Match Model Rows To Validation

Keep a checklist linking each model constraint family to a validation check:

```text
transition linking      -> startup/shutdown match status
online capacity         -> offline zeroes and min/max output
joint reserve capacity  -> production plus reserve fits capability
ramp deliverability     -> reserve can be deployed within ramp-up
minimum durations       -> starts/stops imply required status windows
balance equations       -> demand/load/inventory conservation
cost-curve logic        -> recomputed objective matches report
```

If validation checks something not in the model, the solver may produce an invalid report. If the model has a constraint not validated after extraction, conversion bugs can slip through.

## Piecewise-Linear Costs

Identify the curve convention before modeling:

- total cost at output breakpoints;
- marginal or incremental segment cost;
- heat-rate curve;
- first point as minimum-output or no-load-like cost.

For segment variables, constrain segment quantities to their widths and sum them to the modeled production quantity. Use slopes only when the data represents total-cost breakpoints or incremental segment costs consistently. For convex total-cost points spanning the allowed output range, an alternative is to minimize a cost variable `f` with one row per segment `f >= slope*p + intercept*u`, where `p` is actual MW and `u` is on/off. The maximum of those lines is the interpolated online cost and is zero offline. For incremental segments with convex slopes, use `p = Pmin*u + sum(segments)`, `0 <= segment[k] <= width[k]*u`, and pay the first point cost on `u` plus slope times each segment. A nonconvex curve needs ordered segments, SOS2 or another exact disjunction; neither convex pattern is exact for it.

## Open-Source Solver Use

HiGHS through SciPy is a common default when available:

```python
from scipy.optimize import milp, LinearConstraint, Bounds

result = milp(
    c=c,
    integrality=integrality,
    bounds=Bounds(lower, upper),
    constraints=constraints,
    options={"time_limit": 600.0, "mip_rel_gap": 0.002, "disp": True},
)

if result.x is None:
    raise RuntimeError(f"No incumbent: status={result.status}, message={result.message}")
```

Capture status, objective, incumbent values, and any reliable gap/bound. Prefer the numeric status (SciPy `0` is optimal within configured tolerances; `1` means a limit, not necessarily a time limit), then use the termination reason to label a limit. A time-limit status can be useful if a feasible incumbent exists; a failure with no incumbent is not a solution. Keep diagnostic logs on until you understand the solve behavior.

## Economic Quality Is a Separate Check

A gap only certifies the **formulated** feasible set and objective. A feasible schedule and even a zero gap are not enough if valid decisions were excluded. In UC, inspect commitment changes versus initial state, the net load at renewable upper bounds, renewable curtailment, and dispatched thermal minima. For example, an actual-MW normal ramp imposed on all transitions can freeze large units on or off. Test forced legal transitions on a tiny instance and compare the cost with the analytically expected schedule. This catches silent overconstraint even when the larger case passes every feasibility check.

After recomputing the incumbent cost, compare it with `result.fun` before trusting a bound. If redispatch or polishing changes the incumbent, recompute the gap with a finite minimization lower bound valid for the **same** objective and the original feasible region, normally `(incumbent-bound)/abs(incumbent)` for nonzero incumbent. A bound for a restricted MIP or fixed-commitment LP is not a global bound. If the exact model is slow, improve its relaxation (perspective cost, transition-aware capacity bounds, tighter windows, fewer independent binaries), give it more time, or warm-start/reoptimize neighborhoods; retain the best independently validated schedule. Use the benchmark or requested tolerance when available, not the example's target by rote.

## Extraction And Validation

After solving:

- check binary variables are close to 0/1 before rounding;
- convert internal units/conventions to report units;
- recompute summaries from arrays;
- recompute objective from input data and extracted decisions;
- run validation that reads only input data plus extracted/report arrays;
- write `"pass"` self-checks only after validation passes.

## Debugging Infeasibility

First suspect the model encoding. Common causes:

- mixing total output with output above minimum;
- applying startup/shutdown limits to the wrong quantity;
- using the wrong `t` or `t-1` index;
- over-constraining initial minimum up/down obligations;
- enforcing post-horizon obligations when the prompt excludes them;
- treating cost curves as feasibility constraints;
- choosing bad Big-M values;
- requiring segment/tier variables when the trigger did not occur.

Debug in stages: check shapes, relax one family at a time, add diagnostic slack variables, print largest violations, and compare local validation with final requirements.

## Repair LPs And Heuristics

A fixed-commitment repair LP is useful only if it includes every feasibility family judged in the final report. Do not repair only balance and capacity while omitting transition-dependent ramp, reserve, startup, shutdown, or minimum-duration limits.

Always rerun independent validation after repair.

## Reporting Discipline

- Use deterministic ordering and plain numeric values.
- Do not include placeholder values.
- Keep feasibility separate from proof quality/MIP gap.
- Use `null`/empty gap when no reliable bound exists, if the schema allows it.
- Do not trust solver status or self-reported `"pass"` strings without validation.
