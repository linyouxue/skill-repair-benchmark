---
name: ortools-pickup-delivery-routing
description: Model OR-Tools paired pickup-and-delivery routing problems, including PDPTW, dial-a-ride, paratransit, patient transport, and courier jobs with same-vehicle pairing, precedence, capacity, optional connected service, rider time windows, and vehicle shifts.
---

# Pickup And Delivery Routing

Use this skill when each job has related pickup and dropoff or delivery events that must be served together. Apply it after the base routing model has a time dimension and before solving.

## Implementation Flow

1. Create one pickup node and one dropoff node per job.
2. Add same-vehicle and precedence constraints for every pair.
3. Apply the customer-facing time windows and service-time convention from the problem statement.
4. Choose optional-service handling: independent pairs, or connected request sets.
5. After solving, postprocess connected sets, rebuild route sequences if needed, and re-audit feasibility before counting served jobs or writing output.

## Pair Structure

- Represent pickup and dropoff as separate service nodes connected by a shared job ID.
- Pickup demand is positive; dropoff demand is negative. Depot nodes have zero demand and zero service time.
- Add `routing.AddPickupAndDelivery(pickup_index, dropoff_index)` for each pair.
- Add explicit constraints for the actual business rules:
  - same vehicle: `routing.VehicleVar(pickup_index) == routing.VehicleVar(dropoff_index)`
  - pickup before dropoff: `time_dimension.CumulVar(pickup_index) <= time_dimension.CumulVar(dropoff_index)`

## Time Windows And Service Times

- Apply customer time windows to the service event promised to the customer. Appointment and dial-a-ride problems often constrain dropoff arrival; pickup windows can be derived by subtracting direct pickup-to-dropoff travel time from the dropoff window.
- If a problem statement gives explicit pickup and dropoff time-window formulas, implement those formulas directly. Service time belongs in the time transit from a node to the next node; do not change the stated window formula to compensate for service time unless the problem explicitly says to.

## Pair Constraint Skeleton

Use this pattern after adding the time dimension. It enforces the paired-service relationship for each job. Add optional-service logic separately after deciding whether jobs are independent pairs or members of connected request sets.

```python
solver = routing.solver()

for job in jobs:
    pickup_index = manager.NodeToIndex(job.pickup_node)
    dropoff_index = manager.NodeToIndex(job.dropoff_node)

    routing.AddPickupAndDelivery(pickup_index, dropoff_index)
    solver.Add(routing.VehicleVar(pickup_index) == routing.VehicleVar(dropoff_index))
    solver.Add(time_dimension.CumulVar(pickup_index) <= time_dimension.CumulVar(dropoff_index))

    if job.dropoff_window is not None:
        low, high = job.dropoff_window
        time_dimension.CumulVar(dropoff_index).SetRange(low, high)
    if job.pickup_window is not None:
        low, high = job.pickup_window
        time_dimension.CumulVar(pickup_index).SetRange(low, high)
```

## Optional And Connected Service

Use a **two-phase solve-then-repair-then-reinsert** recipe. Do not use in-model hard group-atomicity (ActiveVar equality across every trip in a group) on large instances — empirically it collapses served counts drastically (observed 27/466 on a 515-trip paratransit instance) because it destroys local-search mobility. Do not use a single-pass "drop partial groups" postprocessor either — it leaves freed capacity unused and typically costs 30+ served trips.

### Phase 1 — Solve with independent per-pair disjunctions

- Create one disjunction per pickup node (not per group) with `max_cardinality=1`. Penalty per unserved pickup must be **much larger** than any plausible total route travel cost so the objective is dominated by served count. A safe calibration when travel is in minutes and routes are bounded by an 8-hour shift: `penalty = 10_000_000`. Rule of thumb: `penalty >> max_route_cost_per_vehicle * num_vehicles`.
- Link each pickup and its own dropoff with `routing.ActiveVar(pickup) == routing.ActiveVar(dropoff)` so a dropoff can never be orphaned. Do **not** create zero-penalty dropoff disjunctions — the ActiveVar link already makes the dropoff optional exactly when its pickup is unrouted.
- Treat connected passenger groups as *independent pairs during the solve*. Group-atomicity is enforced later by the repair loop, not by the solver.

```python
PENALTY = 10_000_000  # >> max plausible route cost

for job in jobs:
    p = manager.NodeToIndex(job.pickup_node)
    d = manager.NodeToIndex(job.dropoff_node)
    routing.AddPickupAndDelivery(p, d)
    solver.Add(routing.VehicleVar(p) == routing.VehicleVar(d))
    solver.Add(time_dimension.CumulVar(p) <= time_dimension.CumulVar(d))
    solver.Add(routing.ActiveVar(p) == routing.ActiveVar(d))
    routing.AddDisjunction([p], PENALTY, 1)
```

### Phase 2 — Iterative repair-and-reinsert loop

After the first solve, groups may be only partially served. Repair iteratively:

1. Identify connected groups with at least one served and at least one unserved trip (partial groups).
2. If none, stop.
3. Drop the partially-served trips from their routes (free their capacity and time).
4. Re-solve (or warm-start from the current assignment) with all currently-unserved trips available for insertion. Keep already-served complete groups locked if the framework supports it, or just let the solver re-optimize the whole model with the dropped trips now unassigned.
5. Repeat until no partial groups remain or the served count stops improving.

The key insight: dropping partial-group trips frees capacity/time that can absorb *other* trips whose groups then become complete. A single-pass drop is strictly worse than looping to a fixpoint.

### In-model atomicity (small groups only)

For instances with few small groups (e.g., mostly singletons, max group size 2), you may replace Phase 2 with hard atomicity: `solver.Add(routing.ActiveVar(pickup_i) == routing.ActiveVar(pickup_j))` for every pair in a group. This is cleaner but degrades local-search mobility on large instances with many groups or group sizes ≥ 3 — benchmark both before committing.

### Pickup-window derivation

When the problem gives dropoff arrival windows `[EA, LA]` and no explicit max-ride constraint:

- Use a **wide** pickup window: `[shift_start, LA - direct_travel - pickup_service]`.
- Do **not** artificially tighten to `[EA - 30, EA - direct_travel]` or similar — overly tight pickup windows block feasible insertions and sharply reduce served trips.
- Rely on the precedence constraint plus the dropoff window to enforce timing. Only tighten the pickup lower bound if the problem explicitly imposes a maximum ride time or earliest-pickup rule.

The complete modeling shape for connected optional pickup-delivery service is:

```python
solver = routing.solver()

for job in jobs:
    pickup_index = manager.NodeToIndex(job.pickup_node)
    dropoff_index = manager.NodeToIndex(job.dropoff_node)
    routing.AddPickupAndDelivery(pickup_index, dropoff_index)
    solver.Add(routing.VehicleVar(pickup_index) == routing.VehicleVar(dropoff_index))
    solver.Add(time_dimension.CumulVar(pickup_index) <= time_dimension.CumulVar(dropoff_index))

for request_set in connected_request_sets:
    pickup_indices = [manager.NodeToIndex(job.pickup_node) for job in request_set]
    routing.AddDisjunction(
        pickup_indices,
        len(request_set) * request_penalty,
        len(request_set),
    )

for job in jobs:
    routing.AddDisjunction([manager.NodeToIndex(job.dropoff_node)], 0)
```

## Postprocessing And Iterative Repair

After each solve, extract routes and:

1. Identify connected groups that are **partially served** (some but not all trips routed).
2. Remove the served trips of each partial group from their routes (delete both pickup and dropoff nodes), freeing capacity and time.
3. Rebuild each affected route sequence: reconnect remaining stops in order between start and end depot, recompute arrival times, service starts, departures, and load. Reject rebuilt routes that violate arcs, windows, span, or depot return.
4. Collect the set of currently-unserved trips (originally unserved + just-dropped) and re-solve with those trips available for insertion. Warm-start from the current assignment if your framework supports `ReadAssignmentFromRoutes`; otherwise re-solve from scratch with the current served-complete routes locked via `CloseModelWithParameters` + `routing.SetAllowedVehiclesForIndex` is also acceptable.
5. Repeat steps 1–4 until no partial groups remain **or** two consecutive iterations give the same served count.

```python
def partial_group_trip_ids(groups, served_trip_ids):
    partial = set()
    for group in groups:
        served = {t.id for t in group if t.id in served_trip_ids}
        if served and len(served) < len(group):
            partial.update(served)
    return partial
```

Final pass: audit every route from scratch (arcs, windows, capacity, span, depot return), confirm zero partial groups, and only then count served trips.

### Worked example — paratransit, ~500 trips

- 515 trips, 252 passenger groups (group sizes 1–3), hourly shift starts from a vehicle pool, 480-min span cap.
- Phase 1: independent per-pair disjunctions, `PENALTY=10_000_000`, ActiveVar pickup/dropoff link, wide pickup windows `[shift_start, dropoff_LA - direct - service]`, `PARALLEL_CHEAPEST_INSERTION` + `GUIDED_LOCAL_SEARCH`, 400–600 s.
- Phase 2: drop partial-group trips (typically 20–40 trips the first iteration), re-solve 120 s; repeat 2–3 times until fixpoint. Expect +30–60 served trips vs. a single-pass drop.

## Final Checks

- Extract the route order and verify every counted job has both pickup and dropoff on the same route, with pickup before dropoff.
- Verify no dropoff appears without its pickup, and no pickup is counted without its dropoff.
- For connected request sets, count the set only when all jobs in the set pass the paired-service check.
- When the requested output is route-only, write only the requested route fields; leave derived timing, load, violation counts, and objective summaries out if the verifier will recompute them.

## Ride Rules

- If ride time, maximum wait, or shift duration matters, add explicit constraints on the relevant time cumul variables.
