---
name: skilltta-task-guidance
---

## What you must produce
Generate a `report.json` that is **internally consistent** and respects all stated constraints:
- Great-circle distances (Earth radius **3960.0 miles**)
- Each vehicle route starts at `depot_start` and ends at `depot_end`
- Each vehicle visits **≥ 1** non-depot station; **no station more than once per vehicle**
- Vehicle load after each stop stays within `[0, vehicle_capacity]`
- Station final inventory stays within `[0, station_capacity]`
- At each stop, **either** pick up **or** drop off (not both)
- Station totals equal the sum across all vehicles’ stops
- `route` and `stops` must agree on the visited stations and their order (excluding the depot tokens)
- Unmet per station is `abs(net_rebalancing_target - net_bike_change)`
- `objective = travel_distance_miles + penalty_weight * total_unmet`
- Report `travel_distance_miles` and `objective` to **≥ 6 decimals**

## Recommended implementation pattern (transferable)
The passing examples consistently use:
- **Constants** declared once (e.g., STOPWORDS) → do the same for `RADIUS = 3960.0`
- **Small helper functions** (tokenize/count; Euclidean distance loop) → do the same for:
  - `haversine_miles(lat1, lon1, lat2, lon2)`
  - `build_distance_matrix(nodes, coord_lookup)`
  - `route_distance(route_nodes, dist_matrix_or_lookup)`
  - `simulate_loads(stops, start_load)`
  - `aggregate_station_totals(vehicles)`
- **Edge-case handling** (empty list, URL removal) → handle:
  - Stations with target 0 (can be unvisited)
  - Targets infeasible due to station inventory bounds
  - Extra vehicles (must still “visit” at least one station)

## Distance computation (must match evaluator)
Use the haversine great-circle distance with radius 3960.0 miles:
1. Convert degrees to radians.
2. `dlat = lat2-lat1`, `dlon = lon2-lon1`
3. `a = sin(dlat/2)^2 + cos(lat1)*cos(lat2)*sin(dlon/2)^2`
4. `c = 2*asin(sqrt(a))`
5. `dist = RADIUS * c`

**Numerical safety:** due to floating error, clamp `a` into `[0, 1]` before `asin`.

Precompute a distance matrix for `depot + all stations` to avoid drift and repeated computation.

**Single source of truth:** use the *same* haversine implementation / precomputed matrix for:
- the optimization objective coefficients, and
- the final recomputation of `travel_distance_miles` from the emitted routes.

**Precision warning:** do **not** round/quantize distances (or use Euclidean/planar approximations) inside the optimization. A route can be “optimal” under rounded/approximate distances but **not** optimal under the evaluator’s exact haversine metric.

## Feasible bike-move bounds per station (before routing)
For station `s` with `initial_bikes` and `station_capacity`:
- If `target > 0` (pickup):
  - `max_pickup = initial_bikes`
  - Choose `pickup = min(target, max_pickup)`
- If `target < 0` (drop):
  - `max_drop = station_capacity - initial_bikes`
  - Choose `drop = min(-target, max_drop)`
Anything beyond those bounds is **provably unmet** regardless of routing.

## Turning station actions into vehicle-feasible sequences
Model each visited stop with a signed demand:
- `d_i = +bikes_picked_up` for pickup stops
- `d_i = -bikes_dropped_off` for drop stops
Load progression constraint:
- `load_after_k = start_load + sum_{i<=k} d_i`
- Must satisfy `0 <= load_after_k <= vehicle_capacity` for all prefixes.

### Choosing a valid start_load for a fixed stop order
Let `S_k = sum_{i<=k} d_i`.
Then a feasible `start_load` exists iff:
- `L_min = -min_k(S_k)`
- `L_max = vehicle_capacity - max_k(S_k)`
- Feasible if `L_min <= L_max`.
Pick a valid `start_load` such as `start_load = clamp(L_min, 0, vehicle_capacity)` (and ensure `<= L_max`).
If infeasible, you must **reorder stops** or **reduce moved quantities** (leaving some unmet) or **split work across vehicles**.

## Practical routing/assignment heuristics (generic, not hard-coded)
Heuristics can produce good solutions quickly, but they are **not guaranteed optimal**. If your evaluation requires the **exact minimum objective**, use an exact optimization method and the optimality checklist below.

Because this is a VRP-like problem with penalties, a reusable heuristic is:
1. **Compute max-satisfiable move** per station using bounds above.
2. If `penalty_weight` is high relative to miles, plan to serve nearly all satisfiable moves; if low, consider skipping distant low-quantity stations.
3. **Cluster stations** (e.g., by nearest-depot angle/quadrant or k-means on coordinates) into `vehicle_count` groups.
4. For each vehicle group, order stops by:
   - nearest neighbor from depot, then
   - optional 2-opt improvement on the station sequence.
5. Convert station targets to stop quantities, then ensure load feasibility:
   - If many drops early, increase `start_load` (within capacity).
   - If capacity violated, move/shift some stations to another vehicle or reduce quantities.
6. If you have more vehicles than “useful” routes, satisfy the “must visit a station” rule by:
   - splitting a station’s quantity across multiple vehicles (preferred), or
   - (only if allowed by your checker) adding a zero-quantity visit (riskier).

## When exact optimal objective is required (do not stop early)
Some benchmarks score an explicit **optimal_cost** item: you can have *all station net quantities correct* yet still fail if your total travel distance (and thus objective) is not globally minimal.

Use this checklist whenever **exact optimal cost** matters:
1. **Optimize the same objective the evaluator uses**
   - Use the exact haversine distances (radius 3960.0) and full floating precision.
   - Use the same distance matrix for optimization and reporting/validation.
   - Avoid any rounded/scaled proxy objective (e.g., rounded miles, Euclidean distance, integer-quantized costs).
2. **If using a MIP/VRP solver, require proven optimality (not just a good incumbent)**
   - Do **not** rely on a nonzero MIP gap limit (e.g., `0.01`).
   - Set **both** relative and absolute gap limits to **0** (or extremely tight).
   - Ensure no other early-stopping limits are binding (time, node, solution limits) unless you are willing to forgo optimality.
   - Check termination: only export a final `report.json` if the solver status is **OPTIMAL** (or explicitly “proven optimal”).
   - If status is `TIME_LIMIT`, `GAP_LIMIT`, `UNKNOWN`, etc., do **not** silently treat the incumbent as final—re-solve with stricter limits/longer time or strengthen the model.
   - For robustness, also verify `primal_obj` equals `dual_bound` (within a tiny tolerance) and the reported gap is ~0.
3. **Do not change routes after the solve**
   - Post-processing that reorders stops, “simplifies” routes, or reassigns stations can destroy optimality even if feasibility remains.
   - If you must reconstruct a route from arc/edge variables, follow the selected successor edges exactly and validate the resulting path (depot → … → depot).
4. **Recompute and verify the reported travel distance**
   - After constructing the final JSON, recompute `travel_distance_miles` from the reported routes using the same precomputed distances.
   - Ensure the summary objective equals `travel_distance_miles + penalty_weight * total_unmet` (within a tiny tolerance).

A solver-agnostic “optimize-to-optimality” pattern:
```text
for time_limit in [10, 30, 120, 600, 1800, 7200]:
    set_relative_gap_limit(0)
    set_absolute_gap_limit(0)
    set_time_limit(time_limit)
    optimize()
    if status is OPTIMAL (proven) and gap == 0:
        break
assert status is OPTIMAL before writing report.json
```

## Consistency checklist before writing report.json
Implement a validation pass (similar spirit to counting/cleaning examples):
- Vehicle-level:
  - Route format: `["depot_start", ..., "depot_end"]`
  - Each vehicle has ≥ 1 station
  - No duplicate station in a vehicle route
  - Stops list matches the route’s station sequence (same stations, same order)
  - Every stop station exists in `data.json` and is not the depot
  - Stop loads satisfy recurrence and capacity bounds
  - `end_load` equals last `load_after_stop`
- Station-level aggregation:
  - `total_bikes_picked_up`/`total_bikes_dropped_off` equal sums across all stops
  - Final inventory `initial - pickup + drop` within bounds
  - `net_bike_change = pickup - drop`
  - `unmet = abs(target - net_bike_change)`
- Summary:
  - `total_unmet` = sum station unmet
  - `unmet_penalty = penalty_weight * total_unmet`
  - `travel_distance_miles` = sum of haversine distances along each vehicle route
  - `objective = travel_distance_miles + unmet_penalty`
  - Print distances/objective with ≥ 6 decimals
- Optimality (only if you claim/need optimal objective):
  - Confirm the optimizer returned **OPTIMAL/proven** status (not just a feasible incumbent)
  - Confirm the optimizer’s objective matches your recomputed objective from the emitted JSON

## Output construction tips
- Include **all vehicles** (1..vehicle_count) and **all stations** listed in `data.json`.
- Use floats in the JSON (even if integer-valued) for compatibility with the requested format.
- Keep stop quantities consistent with the “no pickup and drop at same stop” rule.
