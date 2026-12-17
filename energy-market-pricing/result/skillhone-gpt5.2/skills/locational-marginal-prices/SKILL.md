---
name: locational-marginal-prices
description: "Extract locational marginal prices (LMPs) from DC-OPF solutions using dual values. Use when computing nodal electricity prices, reserve clearing prices, or performing price impact analysis."
---

# Locational Marginal Prices (LMPs)

LMPs are the marginal cost of serving one additional MW of load at each bus. In optimization terms, they are the **dual values** (shadow prices) of the nodal power balance constraints.

## LMP extraction: always define the price mathematically first

Prices are *derivatives of the optimal objective* with respect to a **load perturbation**.
Before reading any “dual values”, pin down:

- Which **period** is priced?
- Is the perturbation applied in the **intact state only**, or **identically across all states** (N-1)?
- Are costs in the objective in **$**, **$/h**, or **$/MWh × MW × hours**?

Once that is clear, dual extraction becomes mechanical.

## Price-period indexing (common trap)

Many task inputs include `horizon.price_period` as a **1-based** period number. Convert it to a 0-based index before indexing Python lists/arrays:

```python
t_star = int(data["horizon"]["price_period"]) - 1
h_t = float(hours[t_star])
```

If the task text specifies a period directly (e.g., “second period”), still prefer the explicit field when it exists.

## LMP Extraction from CVXPY (when available)

CVXPY can expose equality duals via `.dual_value`.
If your nodal balance is written in **MW** (recommended):

```text
Pg_MW_at_bus[i] - Pd_MW[i] = (B @ θ)[i] * baseMVA
```

and your objective counts energy cost as `c1[$/MWh] * Pg_MW * hours`, then the balance dual is in **$/MW** for that period.
Convert to **$/MWh** by dividing by `hours[t]`.

(See the HiGHS sections below for a solver-agnostic approach.)

## LMP Sign Convention

For a balance constraint written as `generation - load == net_export`:
- **Positive LMP**: Increasing load at that bus increases total cost (typical case)
- **Negative LMP**: Increasing load at that bus *decreases* total cost

Negative LMPs commonly occur when:
- Cheap generation is trapped behind a congested line (can't export power)
- Adding load at that bus relieves congestion by consuming local excess generation
- The magnitude can be very large in heavily congested networks (thousands of $/MWh)

Negative LMPs are physically valid and expected in congested systems — they are not errors.

## Multi-period Models: Hours Scaling (MW vs MWh)

In multi-period market clearing, the **objective is usually in dollars**, e.g.:

- Energy offer in $/MWh
- Dispatch variable in MW
- Period duration `h_t` in hours

Then the energy cost term is typically `offer * Pg_MW * h_t`.

That means the dual value you read from a nodal balance equality is often in **$/MW (for that period)**.
To report an LMP in **$/MWh**, divide by the period duration:

- If you compute the marginal objective change for a +1 MW load increase over period `t`,
  then `Δcost ≈ LMP * (1 MW * h_t)` so `LMP = (Δcost / 1 MW) / h_t`.

Practical rule:
- **Duals / sensitivities w.r.t. MW load → divide by hours to get $/MWh**.

Always sanity-check with a tiny finite-difference perturbation (see below).

## Security-Constrained / Multi-State LMPs (N-1, scenarios)

In a security-constrained formulation you often have multiple network “states” (intact + contingencies),
with **shared dispatch variables** but **state-specific angles/flows**.

If the price definition says the extra load is applied **identically in every state**, then the LMP at
(bus i, period t) is the marginal increase of the *single* optimized objective when you increase that
load in *all* state balance constraints.

Implementation guidance:

- If you modeled one balance equality per `(state, period, bus)`, then the load enters **multiple** equalities.
  The correct marginal price is the (possibly weighted) **sum of the corresponding duals**, then apply any
  needed unit conversion (e.g., divide by hours).

Example (equal weighting, load appears with coefficient `-1` in each state’s balance):

```text
LMP_i,t  =  ( - Σ_state  dual_balance[state, t, i] ) / hours[t]
```

(Adjust the sign based on how you wrote the constraint; see SciPy notes below.)

### Common pitfall: taking only the intact-state dual

If you only read the intact state’s balance dual, you are pricing a *different* product: “+1 MW load in the intact grid only”.
That can coincidentally match the requested LMP when **no contingency constraints are binding**, and be wrong when
N‑1 constraints are actually setting dispatch.

Practical guardrail:

- If your model has `n_state` balance rows per bus, your extraction code should visibly sum over `n_state` rows.
- Spot‑check one bus by finite difference where you perturb the load **in every state** (see below).

Why this matters:
- In large LPs/MILPs, dual solutions can be **non-unique**. If you read only one state’s dual (e.g. intact),
  you can accidentally get the right answer in uncongested cases and the wrong answer when contingencies bind.

## LMP Extraction from HiGHS (highspy / SciPy)

Many evaluation harnesses ship with **HiGHS** but not necessarily CVXPY.
You can extract LMPs from either:

- `scipy.optimize.linprog(..., method="highs")` (if SciPy is available)
- `highspy.Highs` directly (common in sandboxed runtimes)

### A) SciPy linprog (HiGHS)

SciPy’s HiGHS interface returns dual (“marginal”) information directly.
This is useful when you solve the settlement/pricing problem as an LP with `scipy.optimize.linprog`.

Key objects:
- `res.eqlin.marginals`: duals for equality constraints (`A_eq x = b_eq`)
- `res.ineqlin.marginals`: duals for inequalities (`A_ub x <= b_ub`)

### B) highspy.Highs (direct)

If SciPy is unavailable, you can still get equality-constraint duals from `highspy`.
Assuming you built the LP rows yourself, keep a map `row_of_balance[(state, t, bus_idx)] -> row`.

HiGHS returns the derivative of the optimal objective with respect to the row bounds:

- For an equality row `lower == upper == b`, `solution.row_dual[row]` equals `d(obj)/d(b)`.

Note: the highspy Python API does **not** expose a `constrDual(...)` method; use the row duals from the solution object.

So if your balance is assembled as:

```text
(A * x) = b
b contains (-Pd_scaled_MW)
```

then for a +1 MW increase in load (i.e. *decrease* in `b` by 1), the marginal cost is:

```text
dcost/dMW = - row_dual[row]
```

For a security-constrained model where the same load perturbation applies in every state:

```text
LMP_$/MWh = ( - Σ_state row_dual[row_of_balance[(state, t*, i)]] ) / hours[t*]
```

Always validate sign/units with a small finite-difference perturbation on a few buses.

### Sign sanity check
For HiGHS in SciPy, the equality marginal is the derivative of the optimal objective with respect to `b_eq`.
A tiny check:

```python
from scipy.optimize import linprog

res = linprog([2.0], A_eq=[[1.0]], b_eq=[1.0], bounds=[(0, None)], method="highs")
# Optimal x=1, objective=2
# d(obj)/d(b_eq)=2
assert abs(res.eqlin.marginals[0] - 2.0) < 1e-9
```

So, if your nodal balance is written with the load on the RHS, e.g.:

```text
(A * x) = b_eq
b_eq includes (-Pd_scaled_MW)
```

then:
- `d(obj)/d(Pd_scaled_MW) = - res.eqlin.marginals[row]`
- `LMP_$/MWh = (- res.eqlin.marginals[row]) / hours[t]`

### Mapping rows → buses/periods/states
When you assemble `A_eq`, keep an index map, e.g.:

```python
row_of_balance = {}  # (state, t, bus_idx) -> row
# while building A_eq:
# row_of_balance[(s, t, i)] = current_row

res = linprog(...)

# LMP for (bus i, price period t*), with load applied in every state
rows = [row_of_balance[(s, t_star, i)] for s in range(n_state)]
dcost_dmw = -sum(res.eqlin.marginals[r] for r in rows)
lmp = dcost_dmw / hours[t_star]
```

## Finite-Difference Cross-Check (robust)

Dual-based LMPs are fast, but when the LP is degenerate the reported duals can be unstable.
A robust definition-consistent check is:

1. Solve settlement LP with original load → objective `J`
2. Increase load at one bus by a small `ε` MW **in the same way the problem statement defines**
   (e.g., apply identically across all states for period 2)
3. Re-solve → objective `J_ε`
4. Estimate `LMP ≈ (J_ε - J) / (ε * hours[t])`

Use this as:
- A sign/unit sanity check during development
- A fallback for a small subset of buses if duals look suspicious

(Doing this for every bus can be expensive on large networks.)

## Reserve Clearing Price

The reserve MCP is the marginal settlement cost of tightening the reserve requirement by 1 MW in the priced period.

- In CVXPY: it is the dual of `sum(Rg) >= R_req`.
- In HiGHS: it is `-row_dual[row]` if you encoded the constraint as `-sum(Rg) <= -R_req`.

Always apply the **same unit conversion** rule as energy:

- If the reserve requirement is in MW and the objective counts reserve scarcity over `hours[t]`, then convert $/MW → $/MWh by dividing by `hours[t]`.

## Finding Binding Lines

Lines at or near thermal limits (≥99% loading) cause congestion and LMP separation. See the `dc-power-flow` skill for line flow calculation details.

### Branch rating column and emergency multipliers

When tasks mention **intact** vs **outage** states, be explicit about which limits apply:

- Intact state: use `RATE_A`.
- Outage states: apply `emergency_limit_multiplier * RATE_A` to **surviving** lines.
- Ignore `RATE_B`/`RATE_C` unless the task explicitly tells you otherwise.

```python
BINDING_THRESHOLD = 99.0  # Percent loading

binding_lines = []
for k, br in enumerate(branches):
    f = bus_num_to_idx[int(br[0])]
    t = bus_num_to_idx[int(br[1])]
    x = float(br[3])
    rate = float(br[5])

    if x != 0 and rate > 0:
        flow_MW = (theta.value[f] - theta.value[t]) * baseMVA / x
        loading_pct = abs(flow_MW) / rate * 100

        if loading_pct >= BINDING_THRESHOLD:
            binding_lines.append({
                "from": int(br[0]),
                "to": int(br[1]),
                "flow_MW": round(float(flow_MW), 2),
                "limit_MW": round(float(rate), 2)
            })
```

## Counterfactual Analysis

To analyze the impact of relaxing a transmission constraint:

1. **Solve base case** — record costs, LMPs, and binding lines
2. **Modify constraint** — e.g., increase a line's thermal limit
3. **Solve counterfactual** — with the relaxed constraint
4. **Compute impact** — compare costs and LMPs

Implementation tip: do **not** mutate the original `branches` array in-place if you need both cases.
Make a copy per case.

```python
# Modify one line limit (e.g., +20%)
branches_cf = branches.copy()
for k in range(n_branch):
    br_from, br_to = int(branches_cf[k, 0]), int(branches_cf[k, 1])
    if (br_from == target_from and br_to == target_to) or \
       (br_from == target_to and br_to == target_from):
        branches_cf[k, 5] *= 1.20
        break

# After solving both cases:
cost_reduction = base_cost - cf_cost  # Should be >= 0

# LMP drop per bus (drop = base - cf)
for bus_num in base_lmp_map:
    drop = base_lmp_map[bus_num] - cf_lmp_map[bus_num]
    # Positive drop means price decreased

# Congestion relieved if the adjusted line is not binding in counterfactual
congestion_relieved = was_binding_in_base and not is_binding_in_cf
```

### Economic Intuition

- **Relaxing a binding constraint** cannot increase cost (may decrease or stay same)
- **Cost reduction** quantifies the shadow price of the constraint
- **LMP convergence** after relieving congestion indicates reduced price separation
