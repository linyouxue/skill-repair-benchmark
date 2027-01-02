---
name: locational-marginal-prices
description: 'Extract locational marginal prices (LMPs) from DC-OPF solutions using dual values. Use when computing nodal electricity prices, reserve clearing prices, or performing price impact analysis.'
---

# Locational Marginal Prices (LMPs)

LMPs are the marginal cost of serving one additional MW of load at each bus. In optimization terms, they are the **dual values** (shadow prices) of the nodal power balance constraints.

## LMP Extraction from CVXPY

To extract LMPs, you must:
1. Store references to the balance constraints
2. Solve the problem
3. Read the dual values after solving

```python
import cvxpy as cp

balance_constraints = []

for i in range(n_bus):
    pg_at_bus = sum(Pg[g] for g in range(n_gen) if gen_bus[g] == i)
    pd = buses[i, 2] / baseMVA  # per-unit MW

    # Create constraint and store reference for dual extraction
    balance_con = pg_at_bus - pd == B[i, :] @ theta
    balance_constraints.append(balance_con)
    constraints.append(balance_con)

prob = cp.Problem(cp.Minimize(cost), constraints)
prob.solve(solver=cp.CLARABEL)

# Extract LMPs from duals.
# Tip: keep full precision; rounding can push errors over a tight tolerance.
lmp_by_bus = []
for i in range(n_bus):
    bus_num = int(buses[i, 0])
    dual_val = balance_constraints[i].dual_value

    # If balance is per-unit, multiply by baseMVA to get $/MWh
    lmp = float(dual_val) * baseMVA if dual_val is not None else 0.0
    lmp_by_bus.append({'bus': bus_num, 'lmp_dollars_per_MWh': lmp})

# Stable ordering for output
lmp_by_bus.sort(key=lambda x: x['bus'])
```

## LMP Sign Convention

For a balance constraint written as `generation - load == net_export`:
- **Positive LMP**: Increasing load at that bus increases total cost (typical case)
- **Negative LMP**: Increasing load at that bus decreases total cost

Negative LMPs commonly occur when:
- Cheap generation is trapped behind a congested line (can't export power)
- Adding load at that bus relieves congestion by consuming local excess generation
- The magnitude can be very large in heavily congested networks (thousands of $/MWh)

Negative LMPs are physically valid and expected in congested systems — they are not errors.

## Reserve Clearing Price

The reserve MCP is the dual of the system reserve requirement constraint:

```python
reserve_con = cp.sum(Rg) >= reserve_requirement
constraints.append(reserve_con)

reserve_mcp = float(reserve_con.dual_value) if reserve_con.dual_value is not None else 0.0
```

The reserve MCP represents the marginal cost of providing one additional MW of reserve capacity system-wide.

## Finding Binding Lines

Lines at or near thermal limits (≥99% loading) cause congestion and LMP separation. See the `dc-power-flow` skill for line flow calculation details.

```python
BINDING_THRESHOLD = 99.0  # percent loading

binding_lines = []
for k, br in enumerate(branches):
    f = bus_num_to_idx[int(br[0])]
    t = bus_num_to_idx[int(br[1])]
    x, rate = br[3], br[5]

    if x != 0 and rate > 0:
        b = 1.0 / x
        flow_MW = b * (theta.value[f] - theta.value[t]) * baseMVA
        loading_pct = abs(flow_MW) / rate * 100.0

        if loading_pct >= BINDING_THRESHOLD:
            binding_lines.append({
                'from': int(br[0]),
                'to': int(br[1]),
                'flow_MW': float(flow_MW),
                'limit_MW': float(rate),
            })
```

## Counterfactual Analysis (Avoid In-Place Mutation)

To analyze the impact of relaxing a transmission constraint:

1. **Solve base case** — record costs, LMPs, and binding lines
2. **Modify constraint** — e.g., increase a line's thermal limit
3. **Solve counterfactual** — with the relaxed constraint
4. **Compute impact** — compare costs and LMPs

### Critical implementation detail

When you run *both* scenarios in the same Python process, **do not mutate shared objects in-place** (e.g., editing `branches[k, 5]` on an array that is later reused for the base case or for pricing). This can silently contaminate your base-case outputs.

Use **separate copies** of the full case data *and* separate result containers.

```python
import copy
import numpy as np

case = load_case('network.json')     # dict containing nested dict/list/ndarray values
base_case = copy.deepcopy(case)      # safe for nested structures
cf_case = copy.deepcopy(case)

branches_base = base_case['branch']
branches_cf = cf_case['branch']

# Identify the target line (example values; replace with your own bus ids)
target_from, target_to = 5, 6

mask = (
    ((branches_cf[:, 0] == target_from) & (branches_cf[:, 1] == target_to))
    | ((branches_cf[:, 0] == target_to) & (branches_cf[:, 1] == target_from))
)
idx = np.where(mask)[0]
if len(idx) != 1:
    raise ValueError(f'Expected exactly one matching branch, found {len(idx)}')
idx = int(idx[0])

old_limit = float(branches_cf[idx, 5])
branches_cf[idx, 5] = 1.20 * old_limit

# Sanity checks: base unchanged; no accidental aliasing
assert np.isclose(branches_base[idx, 5], old_limit)
assert np.isclose(branches_cf[idx, 5], 1.20 * old_limit)
assert not np.shares_memory(branches_base, branches_cf)

base_sol = solve_market(base_case)
cf_sol = solve_market(cf_case)

# IMPORTANT: keep results in independent objects (no shared references)
base_results = {
    'total_cost_dollars_per_hour': base_sol.total_cost / total_hours,
    'lmp_by_bus': list(base_sol.lmp_by_bus),
}
cf_results = {
    'total_cost_dollars_per_hour': cf_sol.total_cost / total_hours,
    'lmp_by_bus': list(cf_sol.lmp_by_bus),
}

# Optional guardrail: if you *expect* a change, check that something moved
max_abs_delta = max(
    abs(a['lmp_dollars_per_MWh'] - b['lmp_dollars_per_MWh'])
    for a, b in zip(
        sorted(base_results['lmp_by_bus'], key=lambda x: x['bus']),
        sorted(cf_results['lmp_by_bus'], key=lambda x: x['bus']),
    )
)
print('max |ΔLMP| =', max_abs_delta)
```

### Economic Intuition

- **Relaxing a binding constraint** cannot increase cost (may decrease or stay the same)
- **Cost reduction** quantifies the value (shadow price) of the constraint
- **LMP convergence** after relieving congestion indicates reduced price separation
