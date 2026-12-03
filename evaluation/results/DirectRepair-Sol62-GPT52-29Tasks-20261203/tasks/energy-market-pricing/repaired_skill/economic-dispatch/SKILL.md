---
name: economic-dispatch
description: "Clear a DC optimal-power-flow energy and spinning-reserve market, compare a thermal-rating counterfactual, and verify costs and feasibility before reporting prices."
---

# Energy dispatch and spinning reserves

## Two-scenario market workflow

1. Parse `network.json` with the JSON loader. Inspect counts, load, active statuses, cost models/degrees, reserve inputs, taps and phase shifts, and confirm a unique in-service target branch in either direction. See `power-flow-data` for the fields.
2. Choose one lossless network convention (see `dc-power-flow`). When MATPOWER is the snapshot **format** and the study calls for the basic nodal DC model and thermal bounds, use the reactance-only model. If full MATPOWER DC conventions are specified, use its tap/phase branch model, shunt demand and enabled angle limits together; don't combine AC admittance diagonals with DC branch equations.
3. Solve the base model. Increase only the named branch's original long-term `RATE_A` by the requested factor and re-solve the *same* model. Do not change impedance, topology, load, generator costs, or reserve inputs; for parallel matches ask which circuit, rather than updating all of them.
4. Accept a qualified optimal solution for each case. Re-evaluate the objective on the dispatch, and independently audit nodal balance by summing signed branch flows (not just by checking the matrix used in the optimization). Verify generator bounds, reserve bounds/coupling and total reserves, thermal bounds, and aggregate MW conservation. A feasible-looking report is not evidence of an optimal dispatch. A material cost increase when only a limit was relaxed is a modeling or solve error.
5. Produce the user's exact schema using balance/reserve duals and the same physical flows that cleared the market. See `locational-marginal-prices`.

### Runnable market solver

`scripts/clear_market.py` uses the sibling `dc-power-flow` helper and writes `report.json` after both solves and checks. It supports model-2 constant/linear/convex quadratic real-power costs and one system-wide reserve requirement with no explicit reserve offer cost. Run from a writable working directory with the snapshot, resolving the script path against the installed skill bundle:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install 'numpy' 'scipy>=1.11' 'cvxpy>=1.6' 'clarabel>=0.9'
.venv/bin/python /path/to/skills/economic-dispatch/scripts/clear_market.py \
  network.json --target FROM_BUS TO_BUS --increase-pct PERCENT \
  --model reactance-only --output report.json
```

Substitute the user-supplied bus IDs and `PERCENT` (`20`, not `0.20`, for a 20% increase). Use `--model matpower` only for that convention. Use an existing compatible environment if available. HiGHS (via SciPy/CVXPY) solves the LP when every quadratic coefficient is zero, even if `NCOST=3`; Clarabel solves the convex QP otherwise. Don't accept an inaccurate solver status as optimal or fill missing duals with zeros. If a solve fails, check units, model conventions, residuals and solver tolerances; do not silently relax constraints. Do not substitute earlier results for a fresh solve.

## Formulation (MW, dollars per hour)

For each in-service generator, choose energy `p[g]` (MW) and reserve `r[g]` (MW):

```text
minimize  Σ_g (c2[g] p[g]^2 + c1[g] p[g] + c0[g])
subject to
    demand + A.T @ flow - G @ p = 0     at each bus (see dc-power-flow)
    p[g] >= PMIN[g]
    0 <= r[g] <= reserve_capacity[g]
    p[g] + r[g] <= PMAX[g]              also implies p[g] <= PMAX[g]
    reserve_requirement - Σ_g r[g] <= 0
    -RATE_A <= flow <= RATE_A          for rated, in-service branches
```

For a copper-plate dispatch with no network constraints, replace nodal balance with total generation equal to modeled demand. For any network study, do not use system balance alone. Offline generators supply neither energy nor reserve. Filter `gencost` and `reserve_capacity` using the *same* original generator row indices. The solver computes both energy and reserves even when no reserve offer prices are provided; do not invent bids. If a different task supplies reserve bids, add the specified offer cost to the objective. When the full requirement is available without dispatch opportunity cost or bids, its marginal price is zero; reserve schedules need not be unique.

`GEN_STATUS`, `PMAX`, `PMIN` are 0-indexed columns 7, 8, 9. Model 2 uses `NCOST` (column 3) coefficients starting at column 4, highest order first; zero-pad **on the left** for costs below degree two. Use **MW** in the cost function even if optimization variables use p.u. Include polynomial constants for modeled online units; startup/shutdown columns are not hourly dispatch costs for a fixed commitment. Use the first `ng` rows for active power if a second `ng` block specifies reactive power. Model 1 needs separate piecewise handling (see [cost reference](references/cost-functions.md)); do not parse it as a polynomial.

## Diagnostics

Total generation: `sum(p)` in MW. Scheduled reserve: `sum(r)` in MW. Uncommitted headroom: `sum(PMAX - p - r)` over online units; additional eligible reserve given dispatch is limited by both that headroom **per unit** and `reserve_capacity - r`. Report objective value in $/hour, not energy payments or reserve settlement payments. Thermal marginal values, not average savings per added MW, determine the benefit of an infinitesimal limit change.

If requested, report per-generator dispatch using the original generator row and external bus ID with `output_MW`, `reserve_MW`, and `pmax_MW`; do not report reserve as generated energy.
