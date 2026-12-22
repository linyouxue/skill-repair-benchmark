---
name: logistics-rules-to-optimization
description: Turn the bike-rebalancing rules (routes + pickup/drop quantities + inventories
  + penalties) into a MIP without over-restricting the feasible space (e.g., avoid
  “all-or-nothing” service or “one vehicle per station” unless explicitly required).
---

## Steps
1. Translate entities and indices from `data.json` into sets:
   - vehicles `v ∈ {0..K-1}`
   - stations `i ∈ {0..n-1}`
   - nodes `START="depot_start"`, `END="depot_end"`, plus stations
   - directed arcs `A ⊆ ( {START}∪stations ) × ( stations∪{END} )` with `i≠j` and **no `(START, END)` arc** when every vehicle must visit at least one station.
2. Model routing with binary arc variables `x[v,i,j] ∈ {0,1}` and enforce **per-vehicle** route feasibility:
   - exactly one arc leaves `START` and exactly one arc enters `END` for each vehicle (with `(START,END)` excluded this forces ≥1 station per vehicle);
   - for every station `i`, `incoming[v,i] == outgoing[v,i]` and `outgoing[v,i] ≤ 1` (this enforces “a vehicle visits a station no more than once”).
   - Do **not** add a global “each station visited by at most one vehicle” constraint; the task only restricts repeats per vehicle, so multiple vehicles may visit the same station if beneficial/necessary.
3. Represent station operations with a **signed integer** service variable per vehicle-station:
   - `s[v,i] > 0` means pickup (vehicle load increases; station inventory decreases)
   - `s[v,i] < 0` means dropoff (vehicle load decreases; station inventory increases)
   - This automatically enforces “at a single stop, do not both pick up and drop off” because one value cannot be both positive and negative.
   Link service to whether the vehicle visits the station:
   ```python
   visit[v,i] = sum_j x[v,i,j]   # outgoing from i, equals 0/1 due to outgoing≤1
   -Q * visit[v,i] <= s[v,i] <= Q * visit[v,i]
   ```
   Avoid the shortcut “if visited then serve the full target”: `s[v,i]` must be a decision variable so the optimizer can choose partial/over/under service when that lowers total objective.
4. Enforce station inventory feasibility using station-level net change `net[i] = sum_v s[v,i]` and initial/maximum inventory:
   - final inventory is `initial_bikes[i] - net[i]`
   - enforce `0 ≤ initial_bikes[i] - net[i] ≤ station_capacity[i]` (equivalently `net[i] ≤ initial_bikes[i]` and `net[i] ≥ -(station_capacity[i]-initial_bikes[i])`).
5. Penalize unmet rebalancing targets with an absolute-deviation slack variable per station:
   ```python
   dev[i] >= net_target[i] - net[i]
   dev[i] >= net[i] - net_target[i]
   dev[i] >= 0
   ```
   Use integer `dev[i]` when bikes are integral.
6. Track vehicle load to enforce `0 ≤ load ≤ Q` at every point and to make reporting `start_load`, `load_after_stop`, and `end_load` straightforward:
   - let `load[v,START]` be the decision `start_load` (bounded in `[0,Q]`)
   - let `load[v,i]` be the load **after** servicing station `i`
   - for any selected arc `(h→i)`, enforce `load[v,i] = load[v,h] + s[v,i]` with standard big‑M equalities; for arcs into `END`, use service `0` so `load[v,END]=end_load`.
7. Objective: minimize
   - travel distance: `∑_{v,(i,j)∈A} dist[i,j] * x[v,i,j]`
   - plus penalty: `penalty_weight * ∑_i dev[i]`.
8. After solving, aggregate per-station totals from the per-vehicle `s[v,i]` values (this guarantees “station-level totals equal the sum across all stops”) and generate stop-level `bikes_picked_up = max(s,0)` / `bikes_dropped_off = max(-s,0)`.

## Expected Result
A MIP formulation that matches the written rules: depot-to-depot routes, no repeated station within a vehicle, feasible vehicle loads and station inventories, flexible partial fulfillment with correct unmet-penalty linearization, and no unnecessary constraints that can block the true optimal objective.
