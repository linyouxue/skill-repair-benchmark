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
- Derive pickup windows carefully. Only use a tight formula like `pickup_tw = [dropoff_EA - max_ride - service, dropoff_LA - direct_travel - service]` when the problem specifies a maximum ride time. If no max-ride constraint is given, let the pickup window be as wide as the vehicle shift (e.g., `[shift_start, dropoff_LA - direct_travel]`) and rely on the precedence constraint plus the dropoff window to enforce timing. Overly tight pickup windows (e.g., `[EA-30, EA-direct]`) frequently block feasible insertions and sharply reduce served trips.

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

- First decide whether each optional job is independent or belongs to a connected request set. Independent jobs may be skipped on their own; connected request sets must be enforced as a group inside the solver.
- Enforce all-or-none **in the model**, not in postprocessing. Postprocessing-based partial-group removal silently discards trips that the solver committed to and locally dominates travel savings; it routinely costs tens of served trips on realistic instances.
- Recipe for each connected request set (one disjunction + hard atomicity links):
  1. Add ONE disjunction over all pickup indices in the set with `max_cardinality = len(request_set)` and a per-unserved-trip penalty that is strictly greater than the maximum possible route cost per node. A safe scale is `request_penalty = max_route_cost_per_node * 10` or larger (e.g., `10_000_000` when travel costs are in minutes). The disjunction penalty is `len(request_set) * request_penalty` so dropping the whole group is paid for per trip.
  2. Link each dropoff's active status to its pickup's: `solver.Add(routing.ActiveVar(pickup) == routing.ActiveVar(dropoff))`. Do NOT create independent zero-penalty dropoff disjunctions - those let the solver skip a dropoff whose pickup is served (or vice versa) and break the pair.
  3. Enforce group atomicity by chaining ActiveVar equalities across every pickup in the group: for every pair `(i, j)` in the same set, `solver.Add(routing.ActiveVar(pickup_i) == routing.ActiveVar(pickup_j))` (equivalently, chain consecutive pairs). This makes the solver treat the whole set as a single serve/skip decision; it cannot commit to a subset.
- Independent (non-connected) optional jobs: a single disjunction per pair is fine. Still link pickup and dropoff ActiveVars with equality so an orphan dropoff can never be routed.

The complete modeling shape for connected optional pickup-delivery service is:

```python
solver = routing.solver()

for job in jobs:
    pickup_index = manager.NodeToIndex(job.pickup_node)
    dropoff_index = manager.NodeToIndex(job.dropoff_node)
    routing.AddPickupAndDelivery(pickup_index, dropoff_index)
    solver.Add(routing.VehicleVar(pickup_index) == routing.VehicleVar(dropoff_index))
    solver.Add(time_dimension.CumulVar(pickup_index) <= time_dimension.CumulVar(dropoff_index))
    # Pair atomicity: a dropoff is routed iff its pickup is routed.
    solver.Add(routing.ActiveVar(pickup_index) == routing.ActiveVar(dropoff_index))

for request_set in connected_request_sets:
    pickup_indices = [manager.NodeToIndex(job.pickup_node) for job in request_set]
    # Single group-level disjunction: pay request_penalty per unserved trip.
    routing.AddDisjunction(
        pickup_indices,
        len(request_set) * request_penalty,
        len(request_set),
    )
    # Group atomicity: all pickups in the set share one serve/skip decision.
    first = pickup_indices[0]
    for other in pickup_indices[1:]:
        solver.Add(routing.ActiveVar(first) == routing.ActiveVar(other))

# Do NOT add independent zero-penalty dropoff disjunctions here; dropoff
# optionality is already induced by the ActiveVar equality links above.
```

## Postprocessing Connected Sets

With the in-model recipe above, partial connected groups are infeasible by construction, so no group-level postprocessing is needed. Only run a final audit to recompute arrival times, service starts, loads, shortcut-arc validity, and depot-return feasibility, and to confirm zero orphan pickups or dropoffs in the output.

**Warning:** Do not fall back to "solve with a relaxed grouped disjunction, then drop partial groups." That pattern commits the solver to pickups whose group is later discarded, destroying served trips (observed: 403 vs 466 reference on a 515-trip paratransit instance). If local search with hard atomicity constraints appears slow, raise the per-trip `request_penalty`, extend the time limit, or use `PARALLEL_CHEAPEST_INSERTION` + `GUIDED_LOCAL_SEARCH` - do not relax the atomicity constraints.

## Final Checks

- Extract the route order and verify every counted job has both pickup and dropoff on the same route, with pickup before dropoff.
- Verify no dropoff appears without its pickup, and no pickup is counted without its dropoff.
- For connected request sets, count the set only when all jobs in the set pass the paired-service check.
- When the requested output is route-only, write only the requested route fields; leave derived timing, load, violation counts, and objective summaries out if the verifier will recompute them.

## Ride Rules

- If ride time, maximum wait, or shift duration matters, add explicit constraints on the relevant time cumul variables.
