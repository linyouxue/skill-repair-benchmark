---
name: scip-opt
description: SCIP optimization with PySCIPOpt. Use when facing an optimization problem with an objective, hard constraints, soft penalties, integer decisions, routing, assignment, scheduling, allocation, packing, capacity, inventory, or service-level rules. Prefer modeling and solving the problem with PySCIPOpt when it is available.
---

# SCIP Optimization

Use SCIP through `pyscipopt` when a task asks you to minimize or maximize an objective subject to constraints.

SCIP is a strong open-source optimization solver with a Python API. It is well suited for mixed-integer optimization, routing-style models, assignment models, capacity planning, inventory movement, scheduling, and problems with soft penalties. For benchmark tasks, a SCIP-backed model plus an independent validator is usually safer than a greedy construction.

## When To Use

Consider PySCIPOpt when the request includes:

- an objective such as minimizing cost, distance, time, unmet demand, or penalty;
- yes/no choices, route arcs, assignments, selected items, or ordering decisions;
- integer or continuous quantities such as load, inventory, flow, served units, or slack;
- hard rules that every valid answer must satisfy;
- soft rules that can be violated with an explicit penalty.

Do not start by installing another optimization package. First check whether PySCIPOpt is already available:

```python
try:
    from pyscipopt import Model, quicksum
except ImportError as exc:
    raise RuntimeError("PySCIPOpt is required for this optimization approach") from exc
```

## Modeling Workflow

1. Identify sets and indices.
   - Examples: vehicles `K`, stations `N`, jobs `J`, periods `T`, arcs `A`.
   - Build explicit mappings when input IDs are not contiguous.

2. Define decision variables.
   - Binary variables for choices, visits, assignments, route arcs, or modes.
   - Integer variables for counts, loads, inventory moves, or unmet units.
   - Continuous variables for flows, costs, times, slacks, or resource levels.

3. Add hard constraints.
   - Conservation, capacity, bounds, linking, continuity, inventory limits, and mutual exclusion.

4. Add soft constraints with explicit slack variables.
   - Never use Python `abs()` on solver expressions.
   - Linearize absolute deviation with two inequalities.

5. Set a single objective.
   - Keep named objective components such as travel cost and penalty cost.

6. Solve with time and gap limits.
   - If you only need a good feasible solution, you may use a time limit and a **positive** MIP gap.
   - If the task is scored on the **exact optimal** objective, do **not** allow a positive gap; require a proven-optimal solve before exporting.

7. Reconstruct and independently validate the output.
   - Recompute objective components and every hard rule from the reported answer.

## Exact Optimality (Benchmarks / Scored Tasks)

Some benchmark tasks award points only if the reported objective matches the **true optimum**. In these cases, it is not enough to have a feasible incumbent.

Checklist:

- **Do not** set a positive MIP gap:
  - keep `limits/gap = 0.0` (or omit it and rely on SCIP defaults), and
  - keep `limits/absgap = 0.0` if you use it.
- Use a time limit large enough to *prove* optimality (or increase it progressively).
- **Gate extraction/export** on optimality:
  - require `status == "optimal"`, or (more defensively) require `model.getGap() <= 1e-9`.
- Do not post-process the solution with heuristics that can change the objective (e.g., re-ordering a route after the solve). Rebuild the reported plan directly from the model variables.
- Ensure the model objective coefficients exactly match the evaluator’s metric:
  - avoid rounding distance matrices/costs,
  - avoid recomputing costs with a different formula/precision than used to build the model.

### Optimize-to-optimality helper (time escalation + status checks)

```python
def _safe_gap(model):
    try:
        return float(model.getGap())
    except Exception:
        return None


def optimize_to_optimality(
    model,
    time_limits=(60.0, 300.0, 1800.0),
    require_gap=0.0,
    gap_tol=1e-9,
):
    """Try progressively larger time limits; only return once optimality is proven."""

    # Enforce “no remaining gap” for exact-optimal tasks.
    try:
        model.setParam("limits/gap", float(require_gap))
    except Exception:
        pass

    last_status = None
    for t in time_limits:
        model.setParam("limits/time", float(t))
        model.optimize()

        last_status = str(model.getStatus()).lower()
        if last_status == "optimal":
            return

        gap = _safe_gap(model)
        if gap is not None and gap <= gap_tol and model.getNSols() > 0:
            # Accept as proven optimal if gap is numerically zero.
            return

        # Otherwise: either keep trying (benchmark setting) or stop early (interactive setting).
        # If no feasible solution yet, more time may still be needed.

    raise RuntimeError(
        f"SCIP did not prove optimality within time_limits={time_limits}; "
        f"status={last_status}, n_sols={model.getNSols()}, gap={_safe_gap(model)}"
    )
```

Note: SCIP does not generally “resume” between separate `optimize()` calls the way some solvers do; prefer setting a sufficiently large final time limit when feasible. The loop above is still useful as an extraction guardrail for benchmark tasks.

## Minimal PySCIPOpt Template

```python
from pyscipopt import Model, quicksum

model = Model("optimization_model")
model.hideOutput()

I = range(n_items)

x = {i: model.addVar(vtype="B", name=f"x_{i}") for i in I}
amount = {
    i: model.addVar(vtype="I", lb=0, ub=capacity[i], name=f"amount_{i}")
    for i in I
}
dev = {i: model.addVar(lb=0, name=f"dev_{i}") for i in I}

for i in I:
    model.addCons(amount[i] <= capacity[i] * x[i])
    model.addCons(amount[i] - target[i] <= dev[i])
    model.addCons(target[i] - amount[i] <= dev[i])

cost = quicksum(fixed_cost[i] * x[i] for i in I)
penalty = penalty_weight * quicksum(dev[i] for i in I)
model.setObjective(cost + penalty, "minimize")

# Time limit: tune as needed.
model.setParam("limits/time", 300.0)

# IMPORTANT:
# - For approximate solutions, you may set a positive gap, e.g. 0.01.
# - For exact-optimal scored tasks, keep gap at 0.0 (or omit) and require OPTIMAL status.
# model.setParam("limits/gap", 0.01)

model.optimize()

status = str(model.getStatus()).lower()
if model.getNSols() == 0:
    raise RuntimeError(f"SCIP found no feasible solution; status={status}")

# Gate export on proven optimality when required by the task.
require_optimal = False  # set True for benchmark/exact-optimal scoring
if require_optimal:
    gap = None
    try:
        gap = float(model.getGap())
    except Exception:
        pass

    proven_opt = (status == "optimal") or (gap is not None and gap <= 1e-9)
    if not proven_opt:
        raise RuntimeError(
            f"SCIP did not prove optimality; status={status}, gap={gap}, n_sols={model.getNSols()}"
        )

objective = float(model.getObjVal())
selected = [i for i in I if model.getVal(x[i]) > 0.5]
```

## Common Patterns

### Binary Activation

Use a binary variable to allow a quantity only when an option is active.

```python
use = {i: model.addVar(vtype="B", name=f"use_{i}") for i in I}
q = {i: model.addVar(lb=0, ub=upper[i], name=f"q_{i}") for i in I}

for i in I:
    model.addCons(q[i] <= upper[i] * use[i])
```

### Assignment

```python
assign = {
    (i, j): model.addVar(vtype="B", name=f"assign_{i}_{j}")
    for i in items
    for j in options
}

for i in items:
    model.addCons(quicksum(assign[i, j] for j in options) == 1)

for j in options:
    model.addCons(quicksum(weight[i] * assign[i, j] for i in items) <= capacity[j])
```

### Absolute Deviation Penalty

```python
dev = {i: model.addVar(lb=0, name=f"dev_{i}") for i in I}

for i in I:
    model.addCons(actual[i] - target[i] <= dev[i])
    model.addCons(target[i] - actual[i] <= dev[i])

penalty_cost = penalty_weight * quicksum(dev[i] for i in I)
```

### Route Arcs

```python
START = "depot_start"
END = "depot_end"
nodes_from = [START, *locations]
nodes_to = [*locations, END]
arcs = [
    (i, j)
    for i in nodes_from
    for j in nodes_to
    if i != j and not (i == START and j == END)
]

x = {
    (k, i, j): model.addVar(vtype="B", name=f"x_{k}_{i}_{j}")
    for k in vehicles
    for i, j in arcs
}

for k in vehicles:
    model.addCons(quicksum(x[k, START, j] for j in locations) == 1)
    model.addCons(quicksum(x[k, i, END] for i in locations) == 1)

    for i in locations:
        incoming = quicksum(x[k, j, i] for j in nodes_from if (j, i) in arcs)
        outgoing = quicksum(x[k, i, j] for j in nodes_to if (i, j) in arcs)
        model.addCons(incoming == outgoing)
        model.addCons(outgoing <= 1)
```

Degree and continuity constraints alone can permit disconnected cycles. Add subtour elimination for routing models.

### MTZ Subtour Elimination

```python
order = {
    (k, i): model.addVar(lb=1, ub=max(1, len(locations)), name=f"order_{k}_{i}")
    for k in vehicles
    for i in locations
}

n = len(locations)
for k in vehicles:
    for i in locations:
        for j in locations:
            if i != j:
                model.addCons(order[k, i] - order[k, j] + n * x[k, i, j] <= n - 1)
```

## Reproducibility

Fix SCIP randomization and thread settings when repeatability matters.

```python
def set_if_available(model, name, value):
    try:
        model.setParam(name, value)
    except Exception:
        pass

for name in [
    "randomization/randomseedshift",
    "randomization/permutationseed",
    "randomization/lpseed",
]:
    set_if_available(model, name, 0)

for name in ["randomization/permutevars", "randomization/permuteconss"]:
    set_if_available(model, name, False)

set_if_available(model, "parallel/maxnthreads", 1)
```

## Extraction And Validation

After solving, reconstruct the answer from variable values and validate it outside SCIP.

```python
def is_selected(var):
    return model.getVal(var) > 0.5

selected_arcs = [(i, j) for i, j in arcs if is_selected(x[vehicle, i, j])]
reported_cost = sum(distance[i, j] for i, j in selected_arcs)

if abs(reported_cost - expected_cost) > 1e-6:
    raise AssertionError("reported objective component does not match reconstruction")
```

Treat SCIP feasibility as necessary but not sufficient. The final reported file still needs independent checks for schema, route reconstruction, capacity, inventory, penalties, and objective arithmetic.

For scored/exact-optimal tasks: also validate that you did not export a non-optimal solve (check status/gap) and that your reconstruction uses the **same** unrounded cost coefficients used in the model.
