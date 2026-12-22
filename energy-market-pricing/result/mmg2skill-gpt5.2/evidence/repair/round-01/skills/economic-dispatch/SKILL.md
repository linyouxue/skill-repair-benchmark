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
5. **Solver selection and optimality (critical when downstream pricing depends on commitment/schedule):**
   - For continuous convex dispatch (LP/QP), use a robust conic/QP solver (e.g., `CLARABEL`) and require an **optimal** termination status.
   - For unit-commitment / other mixed-integer formulations, use a MIP-capable solver and **do not accept time-limit or relaxed-gap incumbents** when the resulting integer schedule feeds a separate settlement/LMP run. Set a tight MIP gap (prefer `mip_rel_gap = 0` or ≤ `1e-8`) and a time limit large enough to prove optimality; if the solve stops early, increase time limit and/or fix scaling/modeling issues rather than loosening the gap.
6. After solving, compute totals in consistent units (MW, MWh, $) and keep the full-precision solution values until final reporting/rounding.

## Expected Result
A feasible dispatch (and reserves) that respects generator limits and reserve coupling; if the formulation is mixed-integer, the resulting schedule is proven-optimal (or at a negligibly small gap) so settlement/LMP results are not contaminated by a different integer plan.
