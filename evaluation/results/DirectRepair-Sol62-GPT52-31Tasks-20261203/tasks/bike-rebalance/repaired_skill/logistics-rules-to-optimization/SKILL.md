---
name: logistics-rules-to-optimization
description: Translate logistics and operations rules into optimization variables and constraints. Use when an operations problem describes vehicles, routes, depots, pickups, dropoffs, inventory, capacity, assignments, time windows, service targets, penalties, resource limits, or other business rules that need to become an optimization model. Includes a small exact bike-rebalancing solver.
---

# Logistics Rules To Optimization

Use this skill when the problem statement gives operational rules in words and the agent must turn them into an optimization model.

The goal is not only routing. The same translation pattern applies to transportation, dispatch, rebalancing, warehouse moves, staffing, scheduling, assignment, capacity planning, production, and service-level problems.

## Bike Rebalancing: Solve for Quality, Not Just Feasibility

For `data.json` tasks with a common depot, great-circle miles (radius `3960.0`), free capacity-bounded **start and end** loads, final-only station inventory bounds, and a penalty on absolute net-target errors:

1. Inspect station count, fleet count/capacity, target signs, penalty weight, and station stock/space. Compute each station's unavoidable error by projecting its target onto `[initial_bikes - station_capacity, initial_bikes]`; a vehicle can contribute at most `vehicle_capacity` in magnitude at one stop. These are **lower bounds** on error, not an instruction to serve every clipped target or to ignore stations with zero targets.
2. For **1–2 vehicles and up to 17 stations**, run the bundled small-instance solver **before** spending time on a vehicle-indexed MIP. It uses the standard library only. `scripts/rebalance_small.py` is relative to this skill's directory. Set `SKILL_DIR` to the directory containing this `SKILL.md` and verify the input and output paths before running:

   ```bash
   python "$SKILL_DIR/scripts/rebalance_small.py" /root/data.json /root/report.json --seconds 30
   ```

   The script writes and rereads the requested JSON, and prints search status, objective, lower bound, and gap separately. If `optimal_within_tolerance`, use the validated report. If a time or frontier limit is hit, keep the incumbent, inspect the gap, and allow more search or use the fallback below. A feasible report or `getNSols() > 0` alone does not establish quality. Keep the best independently reconstructed objective across runs.
3. For larger fleets/instances, use the arc-load formulation below with connectivity enforcement and a feasible warm start. For a quick incumbent, build several geographic partitions/insertions with nonempty routes (allow shared visits for targets larger than truck capacity), then solve quantities on each candidate with `service()` and compare **distance plus penalty**. Reoptimize quantities after relocating, inserting, deleting, or swapping a stop, or reversing a segment. Allocate time for improving the incumbent, not just for extracting and validating it.
4. Preserve the distinction between station-level and per-stop rules. A vehicle visits a station at most once, but different vehicles can visit it. Use signed service per stop; do **not** constrain the sign of each visit to the station target or bound each visit by station stock/space when only **final net** station inventory is constrained. A pickup on one route may offset a dropoff on another. If a variant requires temporal inventory bounds, empty initial trucks, equal depot loads, or fixed depot stock, model those separately; the bundled solver does not impose them.

### How the small solver bounds and searches

- **Distance by visit set:** Held–Karp DP computes `tail[M,j]`, the shortest path from `j in M` through the rest of `M` to the depot. Initialize `tail[{j},j] = d[j,depot]`, use `min(d[j,h] + tail[M−{j},h])` for the recurrence, and obtain `tour[M]` by adding the depot-to-first leg and minimizing over the first stop. Each route uses a nonempty station mask; masks may overlap.
- **Service penalty lower bound:** With `r` visits to a station of target `t`, at most `min(abs(t), r*vehicle_capacity, stock_or_space)` units of its target can be satisfied. Until the visit assignment is decided, use the optimistic `r = vehicle_count`. The sum of remaining errors times the penalty weight is a lower bound even if the actual stop operations are not all in the target direction.
- **Search:** Branch on which vehicles visit each station, including neither and both. Bound partial assignments by the sum of shortest tours of the assigned masks (or the cheapest nonempty tour when a mask is empty), plus the penalty bound. Great-circle distances obey triangle inequality, so visiting more stations cannot lower the shortest tour cost. At complete assignments, try shortest tours but **do not discard an assignment just because those orders give poor service**: branch on order prefixes, and bound each with distance already traveled plus the DP tail and penalty bound. A priority queue explores low bounds first. Only discard subproblems that cannot improve the incumbent (up to tolerance); visit symmetry and route reversal can also be removed under these exact assumptions.
- **Quantities on fixed routes:** Minimize unmet bikes with an integral min-cost circulation. Create a stop node per route visit, load arcs along each route from/to a depot reservoir (capacity `Q`), and both directions between each stop and its station. A depot-to-station accounting arc represents aggregate pickup, capped by initial stock; the reverse represents aggregate dropoff, capped by empty station space. Each direction has marginal cost `-1` for units toward the target and `+1` otherwise, relative to the zero-service penalty. Opposing accounting flows can be canceled without increasing cost (at most one direction has rewarding units). Recover each operation from outgoing minus incoming vehicle load, so a stop cannot both pick up and drop off. With integral capacities the circulation gives integral loads. This solves the service problem on those orders, not a greedy loading policy.

### Fallback: MIP with bike loads on arcs

For each permitted route arc, use `x[v,i,j]` (binary travel) and `f[v,i,j]` (physical bike load), with `0 <= f[v,i,j] <= Q*x[v,i,j]`. Enforce the depot degrees, station in/out degrees and per-vehicle connectivity from `routing-subtour-elimination`. At a station, set signed service to `sum_out(f) - sum_in(f)`. Starting and ending arc flows are independently bounded; no extra start/end propagation constraints or pickup/dropoff mode binaries are needed. Use one station net variable (sum of its service across routes), station inventory bounds, and absolute-deviation slacks. Tighten each slack's lower bound by the unavoidable inventory error. Arc loads may be continuous for the final-only/free-depot-load case: fix the incumbent routes and solve the integral circulation to recover whole-bike operations without rounding dependent loads independently. If adding other coupling constraints, recheck integrality or use explicit integer loads.

Record the solver status, incumbent, and best bound. A time-limited MTZ solve from scratch can find legal tours yet leave excess mileage even when the minimum possible station penalty is attained. If progress stalls, change the construction/search or improve the incumbent with fixed-route service and route neighborhoods rather than merely asserting validity. Recompute travel from coordinates and every summary field from the chosen stops before writing `report.json`.

## Rule Translation Workflow

1. List the entities.
   - Examples: vehicles, locations, depots, jobs, workers, machines, products, arcs, time periods.

2. Choose the decision state.
   - Binary variables for yes/no choices.
   - Integer variables for counts, loads, inventory, units moved.
   - Continuous variables for time, flow, cost, utilization, or fractional quantities.

3. Convert each business rule into one of these patterns.
   - Conservation: what enters equals what leaves, plus/minus changes.
   - Capacity: quantity cannot exceed a limit.
   - Linking: a quantity is allowed only if a binary decision is active.
   - Assignment: exactly one, at most one, or at least one choice.
   - Sequence: if one action follows another, update load/time/state.
   - Compatibility: prohibit impossible combinations.
   - Soft penalty: add slack for unmet demand or violation cost.

4. Add the objective last.
   - Keep named components such as travel cost, labor cost, inventory penalty, unmet demand penalty.

5. Extract and independently validate the answer.
   - Recompute routes, loads, assignments, inventory, penalties, and objective from the output data.

## Variable Patterns

### Selection and Assignment

Use binary variables when an option is selected.

```python
x = {(i, j): model.addVar(vtype="B", name=f"x_{i}_{j}") for i in I for j in J}
```

Common rules:

```python
# each item i assigned to exactly one option j
for i in I:
    model.addCons(quicksum(x[i, j] for j in J) == 1)

# option j can handle at most capacity[j] items
for j in J:
    model.addCons(quicksum(x[i, j] for i in I) <= capacity[j])
```

### Route Arcs

Use binary arc variables when the order of visits matters.

```python
x = {
    (v, i, j): model.addVar(vtype="B", name=f"x_{v}_{i}_{j}")
    for v in vehicles
    for i, j in arcs
}
```

Use `x[v, i, j] = 1` to mean vehicle/resource `v` goes directly from node `i` to node `j`.

### Visit Indicator

Define visit from route arcs instead of creating a second binary unless the model needs it repeatedly.

```python
visit = quicksum(x[v, i, j] for j in to_nodes if j != i)
```

If a standalone variable is useful:

```python
visit = {(v, i): model.addVar(vtype="B", name=f"visit_{v}_{i}") for v in vehicles for i in locations}

for v in vehicles:
    for i in locations:
        model.addCons(visit[v, i] == quicksum(x[v, i, j] for j in to_nodes if j != i))
```

### Quantity, Load, Inventory, and Time

```python
load = {(v, i): model.addVar(vtype="I", lb=0, ub=vehicle_capacity, name=f"load_{v}_{i}") for v in vehicles for i in nodes}
service = {(v, i): model.addVar(vtype="I", lb=-vehicle_capacity, ub=vehicle_capacity, name=f"service_{v}_{i}") for v in vehicles for i in locations}
inventory = {(i, t): model.addVar(vtype="I", lb=0, ub=storage_capacity[i], name=f"inventory_{i}_{t}") for i in locations for t in periods}
arrival = {(v, i): model.addVar(vtype="C", lb=0, name=f"arrival_{v}_{i}") for v in vehicles for i in nodes}
```

Use integer variables for physical unit counts when the output must be integer-valued.

## Common Logistics Rules

| Business Rule | Variable Choice | Constraint Pattern |
| --- | --- | --- |
| Choose exactly one option | `x[i,j]` binary | `sum_j x[i,j] == 1` |
| Choose at most one option | `x[i,j]` binary | `sum_j x[i,j] <= 1` |
| Open facility before assigning to it | `open[j]`, `assign[i,j]` binary | `assign[i,j] <= open[j]` |
| Resource capacity | quantity variable | `sum_i q[i,j] <= capacity[j]` |
| Quantity only if selected | `q[i]`, `use[i]` | `q[i] <= M * use[i]` |
| Fixed cost if used | `use[i]` binary | add `fixed_cost[i] * use[i]` to objective |
| Mutually exclusive modes | mode binaries | `sum_m mode[i,m] <= 1` |
| Incompatible pair | two binaries | `x[a] + x[b] <= 1` |
| Demand must be met | flow/quantity | `supply_to[i] >= demand[i]` |
| Demand may be unmet | nonnegative slack | `served[i] + unmet[i] >= demand[i]` |
| Absolute deviation penalty | nonnegative slack | `actual-target <= dev`, `target-actual <= dev` |
| Inventory balance | inventory variables | `inv[t+1] = inv[t] + inbound - outbound` |
| Station/storage upper bound | inventory variable | `inv[i,t] <= capacity[i]` |
| Cannot remove unavailable stock | move variable | `outbound[i,t] <= inv[i,t]` |
| Vehicle starts at depot | arc variables | `sum_j x[v, START, j] == use_vehicle[v]` |
| Vehicle ends at depot | arc variables | `sum_i x[v, i, END] == use_vehicle[v]` |
| Route continuity | arc variables | `incoming[v,i] == outgoing[v,i]` |
| Visit at most once | arc variables | `outgoing[v,i] <= 1` |
| Split service allowed | arc/quantity variables | omit global single-visit; aggregate quantities over resources |
| Time window | arrival variable | `earliest[i] <= arrival[v,i] <= latest[i]` when visited |
| Travel time propagation | arc + arrival | `arrival[j] >= arrival[i] + service_time[i] + travel[i,j] - M(1-x[i,j])` |
| Precedence | start/arrival variables | `start[b] >= finish[a]` |
| Route duration limit | arc variables | `sum travel[i,j] * x[v,i,j] <= max_duration[v]` |

## Constraint Examples

### Capacity

```python
for r in resources:
    model.addCons(quicksum(amount[i, r] for i in items) <= capacity[r])
```

### Quantity Allowed Only When Active

Use the tightest possible `M`.

```python
for i in items:
    model.addCons(quantity[i] <= upper_bound[i] * use[i])
```

### Soft Demand Satisfaction

```python
unmet = {i: model.addVar(vtype="I", lb=0, name=f"unmet_{i}") for i in customers}

for i in customers:
    model.addCons(served[i] + unmet[i] >= demand[i])

penalty_cost = quicksum(penalty[i] * unmet[i] for i in customers)
```

### Absolute Target Deviation

Never use Python `abs()` on solver expressions.

```python
dev = {i: model.addVar(vtype="C", lb=0, name=f"dev_{i}") for i in items}

for i in items:
    model.addCons(actual[i] - target[i] <= dev[i])
    model.addCons(target[i] - actual[i] <= dev[i])
```

### Depot Start and End

If every vehicle must be used:

```python
for v in vehicles:
    model.addCons(quicksum(x[v, START, j] for j in locations) == 1)
    model.addCons(quicksum(x[v, i, END] for i in locations) == 1)
```

If vehicles are optional:

```python
use_vehicle = {v: model.addVar(vtype="B", name=f"use_vehicle_{v}") for v in vehicles}

for v in vehicles:
    model.addCons(quicksum(x[v, START, j] for j in locations) == use_vehicle[v])
    model.addCons(quicksum(x[v, i, END] for i in locations) == use_vehicle[v])
```

### Route Continuity and At-Most-Once Visits

```python
for v in vehicles:
    for i in locations:
        incoming = quicksum(x[v, j, i] for j in from_nodes if j != i)
        outgoing = quicksum(x[v, i, j] for j in to_nodes if j != i)

        model.addCons(incoming == outgoing)
        model.addCons(outgoing <= 1)
```

This means vehicle `v` visits location `i` no more than once. It does not prevent a different vehicle from also visiting `i`.

### Global Single-Visit Rule

Use only when the real rule forbids split service across vehicles/resources.

```python
for i in locations:
    model.addCons(
        quicksum(x[v, i, j] for v in vehicles for j in to_nodes if j != i) <= 1
    )
```

Do not add this rule when a large pickup/dropoff target may need multiple vehicles.

### Load or State Transition Along Selected Arcs

If `state[j] = state[i] + change[j]` when arc `(i, j)` is used:

```python
M = 2 * vehicle_capacity

for v in vehicles:
    for i, j in arcs:
        change_at_j = service[v, j] if isinstance(j, int) else 0
        model.addCons(load[v, j] - load[v, i] - change_at_j <= M * (1 - x[v, i, j]))
        model.addCons(load[v, j] - load[v, i] - change_at_j >= -M * (1 - x[v, i, j]))
```

This pattern works for load, arrival time, battery charge, inventory state, and other route-dependent state variables. Pick `M` from real variable bounds.

### Time Windows

```python
for v in vehicles:
    for i in locations:
        visit_i = quicksum(x[v, i, j] for j in to_nodes if j != i)
        model.addCons(arrival[v, i] >= earliest[i] - horizon * (1 - visit_i))
        model.addCons(arrival[v, i] <= latest[i] + horizon * (1 - visit_i))

    for i, j in arcs:
        if j in locations:
            model.addCons(
                arrival[v, j] >= arrival[v, i] + service_time.get(i, 0) + travel_time[i, j] - horizon * (1 - x[v, i, j])
            )
```

## Inventory Pickup/Dropoff Pattern

For rebalancing or material movement, define one signed service variable. Recommended convention:

- `service[v, i] > 0`: pickup from location `i`, vehicle load increases, location inventory decreases.
- `service[v, i] < 0`: dropoff to location `i`, vehicle load decreases, location inventory increases.

```python
service = {
    (v, i): model.addVar(vtype="I", lb=-vehicle_capacity, ub=vehicle_capacity, name=f"service_{v}_{i}")
    for v in vehicles
    for i in locations
}

for v in vehicles:
    for i in locations:
        visit_i = quicksum(x[v, i, j] for j in to_nodes if j != i)
        model.addCons(service[v, i] <= vehicle_capacity * visit_i)
        model.addCons(service[v, i] >= -vehicle_capacity * visit_i)

for i in locations:
    net_change = quicksum(service[v, i] for v in vehicles)
    free_space = storage_capacity[i] - initial_inventory[i]

    model.addCons(net_change <= initial_inventory[i])  # pickup cannot exceed stock
    model.addCons(net_change >= -free_space)           # dropoff cannot exceed space
```

If the target is a desired net pickup/dropoff:

```python
unmet = {i: model.addVar(vtype="I", lb=0, name=f"unmet_{i}") for i in locations}

for i in locations:
    net_change = quicksum(service[v, i] for v in vehicles)
    model.addCons(net_change - target[i] <= unmet[i])
    model.addCons(target[i] - net_change <= unmet[i])
```

Extract pickup/dropoff output as:

```python
picked_up = max(service_value, 0)
dropped_off = max(-service_value, 0)
```

## Objective Assembly

Build named components:

```python
travel_cost = quicksum(distance[i, j] * x[v, i, j] for v in vehicles for i, j in arcs)
fixed_cost = quicksum(vehicle_fixed_cost[v] * use_vehicle[v] for v in vehicles)
penalty_cost = quicksum(penalty[i] * unmet[i] for i in customers)

model.setObjective(travel_cost + fixed_cost + penalty_cost, "minimize")
```
