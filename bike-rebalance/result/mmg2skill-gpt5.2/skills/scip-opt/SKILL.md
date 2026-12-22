---
name: scip-opt
description: Build and solve the bike-rebalancing MIP with PySCIPOpt, ensure the solve
  is globally optimal (not just feasible), and write a fully validated `report.json`.
---

## Steps
1. Verify PySCIPOpt is available before modeling:
   ```python
   from pyscipopt import Model, quicksum
   import pyscipopt
   print("pyscipopt", pyscipopt.__version__)
   ```
2. Create the SCIP model and set repeatable/strong solve parameters for “optimal_cost” tasks:
   - hide output (`model.hideOutput()`),
   - single thread (`parallel/maxnthreads = 1` when available),
   - set a time limit that fits the task budget (e.g., `limits/time = 800`),
   - require proven optimality (`limits/gap = 0.0`), since the grader checks global optimum.
3. Build the full (non-simplified) formulation:
   - routing arc binaries `x[v,i,j]`,
   - signed integer service `s[v,i]` (do **not** hardcode `s=target*visit`),
   - station deviation `dev[i]` for unmet targets,
   - vehicle loads `load[v,node]`,
   - plus subtour elimination (MTZ or flow-based) so selected arcs form a single `START→...→END` path.
4. Optimize and **verify** solution quality:
   - require `model.getNSols() > 0`;
   - check `model.getStatus()` and the final optimality gap (e.g., `model.getGap()` when available);
   - only treat the plan as optimal when status is optimal / gap is zero; otherwise tighten the model (stronger subtour method, tighter big‑M, more time) and re-solve.
5. Extract each vehicle route by following selected arcs from `depot_start` to `depot_end`, then build:
   - `vehicle_id = v+1` in the report (keep internal indices 0-based if convenient),
   - `route`: `["depot_start", <station_id...>, "depot_end"]`
   - `stops`: one entry per visited station in route order with:
     - `bikes_picked_up = max(s[v,i], 0)`
     - `bikes_dropped_off = max(-s[v,i], 0)`
     - `load_after_stop` from `load[v,i]` (or computed sequentially)
   - `start_load = load[v,START]`, `end_load = load[v,END]`
   Ensure every vehicle has at least one station in its route (no `START→END` empty tour).
6. Aggregate the station-level fields across all vehicles (include **every** station from `data.json` in the `stations` list):
   - `total_bikes_picked_up`, `total_bikes_dropped_off` = sums over all vehicle stops at that station,
   - `net_bike_change = picked_up - dropped_off`,
   - `unmet_rebalancing_amount = abs(net_rebalancing_target - net_bike_change)`.
7. Recompute `travel_distance_miles` from the reported routes using the same great-circle function and compute:
   - `total_unmet_rebalancing_amount = sum(unmet_rebalancing_amount)`
   - `unmet_rebalancing_penalty = penalty_weight * total_unmet_rebalancing_amount`
   - `objective = travel_distance_miles + unmet_rebalancing_penalty`
   Validate that these match the per-station and per-vehicle operations and all bounds (vehicle load bounds, station inventory bounds, no repeated stations per vehicle, and “no pickup+dropoff at a stop”).
8. Write the final artifact to `/root/report.json` and (optionally) print the key summary numbers for quick inspection.

## Expected Result
A `/root/report.json` that (1) matches the required schema, (2) is internally consistent when independently recomputed, and (3) is solved to globally optimal objective value (passing the `optimal_cost` test, not just station-level feasibility/optimality).
