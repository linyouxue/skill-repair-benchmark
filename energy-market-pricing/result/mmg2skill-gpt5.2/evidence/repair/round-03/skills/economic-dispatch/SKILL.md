---
name: economic-dispatch
description: Formulate and solve generation + reserve dispatch problems (including
  DC-network constraints when needed), with correct MATPOWER cost handling and solver/optimality
  practices for both continuous and mixed-integer cases.
---

## Steps
1. Parse MATPOWER arrays and indices correctly:
   - `gen[:,0]` = GEN_BUS, `gen[:,8]` = PMAX, `gen[:,9]` = PMIN
   - Use `bus_num_to_idx` to map each generator’s bus to the bus index used in constraints.
2. Build the generation cost from `gencost` (polynomial model type 2), supporting `NCOST` 1/2/3:
   ```python
   ncost = int(gencost[i,3])
   # coefficients start at gencost[i,4], highest order first
   ```
3. Add reserve co-optimization when required:
   - Decision vars: `Pg` (energy) and `Rg` (reserve, MW)
   - Constraints: `Rg >= 0`, `Rg <= reserve_capacity[i]`, and **capacity coupling** `Pg_MW + Rg <= PMAX`.
   - Enforce the system reserve requirement (per period if multi-period).
4. Enforce power balance:
   - Single-bus / copperplate: `sum(Pg) == total_load`
   - Networked DC-OPF: use **nodal balance + angles + line limits** (see `dc-power-flow` skill).
5. **Mixed-integer commitment: model binaries efficiently, then solve to proven optimality.**
   - If a subset of units must be **off or on for one contiguous block** of whole periods (e.g., `commitment.units`), enumerate feasible on-block **patterns** (including “off”) and use one binary selection per unit (pattern selection) instead of per-period `on/start/stop` binaries. Derive `on`, `start`, `stop` indicators as linear expressions of pattern binaries.
   - Enforce start-slot limits via **pattern-derived start counters**, e.g. `start_count[t] = Σ_units start_indicator[unit,t]`, then `start_count[t] <= max_starts_per_period[t]` (this replaces `cp.sum(start[:,t])` logic when `start` variables are removed).
   - Compute startup-fuel withdrawals `Q` and any other start-dependent totals directly from each chosen pattern’s **start period** (and station mode), rather than referencing removed `start[unit,t]` variables.
   - Precompute and add **fixed commitment cost** implied by the selected patterns (startup + no-load over online hours) as a single term (e.g., `total_cost += fixed_commit_cost`) instead of looping over legacy `on/start` variables.
   - When tuning solver settings (especially `mip_time_limit`), update **every physical-dispatch solve call site** consistently (e.g., base + counterfactual), then validate with:
     - `python3 -m py_compile solve_market.py`
     - a quick search for stale references like `on[`, `start[`, `stop[`.
   - Solve with a MIP-capable solver (e.g., HiGHS) using a zero/near-zero gap (prefer `mip_rel_gap = 0` or ≤ `1e-8`) and a time limit that can actually return `optimal` within the overall runtime budget. If you see `user_limit/time_limit`, treat the physical run as **not done**: simplify/reduce binaries further and/or raise the limit (within budget), and re-run; do **not** proceed to settlement/LMPs.
   - Also avoid shadowing imported module aliases (e.g., don’t assign to `sp` if you use `import scipy.sparse as sp`).
6. After solving, compute totals in consistent units (MW, MWh, $) and keep the full-precision solution values until final reporting/rounding.

## Expected Result
A feasible dispatch (and reserves) that respects generator limits and reserve coupling; if the formulation is mixed-integer, the resulting schedule is solved to optimality so settlement/LMP results match the intended physical plan.
