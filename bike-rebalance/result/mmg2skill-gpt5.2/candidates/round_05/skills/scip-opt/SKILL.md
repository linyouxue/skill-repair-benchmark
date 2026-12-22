---
name: scip-opt
description: Build and solve the bike-rebalancing MIP with PySCIPOpt, and always write
  a fully validated `report.json` from the best available SCIP solution (optimal if
  proven, otherwise best incumbent).
---

## Steps
1. In the terminal, verify PySCIPOpt is available before modeling (run the snippet as a real command and confirm you see the version printed):
   ```bash
   python - <<'PY'
   from pyscipopt import Model, quicksum
   import pyscipopt
   print("pyscipopt", pyscipopt.__version__)
   PY
   ```
2. Create the SCIP model and set solve parameters so the *entire* Python run (build + solve + extraction + write) can finish within the terminal execution timeout you are using:
   - single thread (`parallel/maxnthreads = 1` when available),
   - a SCIP time limit with buffer for writing/validation (for this benchmark, prefer `limits/time` on the order of a few minutes, not `800`),
   - only hide solver output (`model.hideOutput()`) if you still keep your own phase/status prints (so you can tell the run finished and wrote the file).
3. In one executable Python run (single script file or heredoc), load `data.json`, build distances with the required great-circle metric (Earth radius `3960.0`), then build the full (non-simplified) formulation:
   - routing arc binaries `x[v,i,j]` over arcs from `{START}∪stations` to `stations∪{END}` with `(START,END)` excluded,
   - signed integer service `s[v,i]` (do **not** hardcode `s=target*visit`),
   - station deviation `dev[i]` for unmet targets,
   - vehicle loads `load[v,node]` to enforce capacity along the route,
   - plus subtour elimination (default to MTZ for ~20 stations).
   Use unbuffered prints around major phases (e.g., “building…”, “optimizing…”, “extracting…”, “wrote report…”) so the terminal transcript clearly shows completion.
4. Optimize and proceed with solution extraction whenever SCIP has an incumbent:
   - call `model.optimize()` (with the SCIP time limit from Step 2 so this call returns in time to write the report);
   - if `model.getNSols() > 0`, extract from `sol = model.getBestSol()` even when `model.getStatus()` is `timelimit`/`gaplimit` (do not abort just because optimality wasn’t proven);
   - if `model.getNSols() == 0`, build a deterministic fallback feasible plan so `report.json` is still produced (e.g., send each vehicle to a distinct nearest station and perform 0 pickup/0 dropoff with constant loads).
5. Extract each vehicle route by following selected arcs from `START` to `END`, then build per-vehicle report fields:
   - `vehicle_id = v+1`,
   - `route`: `["depot_start", <station_id...>, "depot_end"]`
   - `stops`: one entry per visited station in route order with:
     - `bikes_picked_up = max(s[v,i], 0)`
     - `bikes_dropped_off = max(-s[v,i], 0)`
     - `load_after_stop` computed sequentially:
       `load = start_load; load += s[v,i]` at each stop
   - `start_load` from the model (or 0.0 in fallback), `end_load` from the final sequential load  
   Ensure every vehicle has at least one station in its route (no `START→END` empty tour).
6. Aggregate station-level fields across all vehicles (include **every** station from `data.json` in the `stations` list):
   - `total_bikes_picked_up`, `total_bikes_dropped_off` = sums over all vehicle stops at that station,
   - `net_bike_change = picked_up - dropped_off`,
   - `unmet_rebalancing_amount = abs(net_rebalancing_target - net_bike_change)`.
7. Recompute `travel_distance_miles` from the reported routes using the same great-circle function and compute:
   - `total_unmet_rebalancing_amount = sum(unmet_rebalancing_amount)`
   - `unmet_rebalancing_penalty = penalty_weight * total_unmet_rebalancing_amount`
   - `objective = travel_distance_miles + unmet_rebalancing_penalty`
   Validate that these match the per-station and per-vehicle operations and all bounds (vehicle load bounds, station inventory bounds, no repeated stations per vehicle, and “no pickup+dropoff at a stop”).
8. Write the final artifact to `/root/report.json`, then immediately reload and sanity-check it (file exists, JSON parses, and recomputed summary matches). Ensure you see the completion print in the terminal; do not stop until it appears and `/root/report.json` exists:
   ```python
   import json
   from pathlib import Path
   Path("/root/report.json").write_text(json.dumps(report, indent=2))
   reloaded = json.loads(Path("/root/report.json").read_text())
   print("wrote /root/report.json with", len(reloaded["vehicles"]), "vehicles and", len(reloaded["stations"]), "stations")
   ```

## Expected Result
A `/root/report.json` is always produced and internally consistent; when SCIP proves optimality it should pass `optimal_cost`, and when it hits a limit it still outputs the best feasible incumbent instead of failing with no report.
