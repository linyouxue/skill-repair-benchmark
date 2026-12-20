# All-Or-None Connected-Group Modeling

Use when the scorer counts a connected request set only if every member pickup-dropoff pair is served, and partial service yields zero credit (paratransit passenger groups, multi-leg shipments, bundled care plans).

The baseline grouped disjunction `AddDisjunction(pickup_indices, len(group)*penalty, max_cardinality=len(group))` charges the solver only for *dropped* members. That makes partial service strictly cheaper than full service (skip the hardest-to-insert member) and strictly cheaper than full rejection (serve the easiest members for free). The search-time optimum diverges from the all-or-none scored optimum, and a postprocess that drops partial groups then wipes out that progress.

Align the search-time signal with the scored rule by linking each group's members through their `ActiveVar`s so partial groups cost the full group penalty during search.

## Branch A — Auxiliary boolean (conjunction of ActiveVars)

Preferred when group sizes are moderate-to-large or the solver struggles with hard equality during insertion. The group earns a penalty-free "served" credit only when *every* member is active; partial groups pay the full group penalty.

```python
solver = routing.solver()

for job in jobs:
    pickup_index = manager.NodeToIndex(job.pickup_node)
    dropoff_index = manager.NodeToIndex(job.dropoff_node)
    routing.AddPickupAndDelivery(pickup_index, dropoff_index)
    solver.Add(routing.VehicleVar(pickup_index) == routing.VehicleVar(dropoff_index))
    solver.Add(time_dimension.CumulVar(pickup_index) <= time_dimension.CumulVar(dropoff_index))
    # Each individual pickup/dropoff is optional with zero own-penalty; the group
    # penalty below is what drives served-count.
    routing.AddDisjunction([pickup_index], 0)
    routing.AddDisjunction([dropoff_index], 0)

group_served_bools = []
for group in connected_request_sets:
    member_actives = [
        routing.ActiveVar(manager.NodeToIndex(job.pickup_node)) for job in group
    ]
    group_served = solver.IntVar(0, 1, f"group_{id(group)}_served")
    # group_served == 1 iff all member pickups are active
    solver.Add(group_served == solver.Min(member_actives))
    group_served_bools.append(group_served)
    # Pay len(group) * request_penalty when the group is NOT fully served.
    # Attach the penalty via the objective rather than AddDisjunction so the
    # cost triggers on partial groups, not just fully dropped ones.
    routing.AddVariableMinimizedByFinalizer(group_served)  # tie-break toward serving
    # Add the group-level cost to the objective:
    not_served = solver.IntVar(0, 1, f"group_{id(group)}_unserved")
    solver.Add(not_served == 1 - group_served)
    routing.AddWeightedVariableMinimizedByFinalizer(
        not_served, len(group) * request_penalty
    )
```

If `AddWeightedVariableMinimizedByFinalizer` is unavailable in the installed OR-Tools build, express the group cost by registering a zero-transit callback whose node cost on a synthetic "group indicator" node absorbs the penalty, or by summing weighted `not_served` into an explicit cost variable passed through `routing.AddVariableMinimizedByFinalizer`. The key invariant: dropping any proper subset of a group must cost the solver at least `len(group) * request_penalty` during search.

## Branch B — Hard ActiveVar equality

Preferred when groups are small (2–3 pairs), the instance has slack, and the executor can accept more constrained local-search moves. All members of a group are forced to share a single served/unserved state, so the solver never evaluates a partial-group move.

```python
solver = routing.solver()

for group in connected_request_sets:
    pickup_actives = [
        routing.ActiveVar(manager.NodeToIndex(job.pickup_node)) for job in group
    ]
    anchor = pickup_actives[0]
    for other in pickup_actives[1:]:
        solver.Add(other == anchor)
    # Only one disjunction is needed for the group; penalty applies when the
    # shared state is 0 (group fully dropped), because partial states are
    # now infeasible.
    pickup_indices = [manager.NodeToIndex(job.pickup_node) for job in group]
    routing.AddDisjunction(pickup_indices, len(group) * request_penalty, len(group))
```

Hard equality can make insertion heuristics stall on large groups (`PARALLEL_CHEAPEST_INSERTION` will reject any insertion that would create a partial state, even transiently). If first-feasible is not reached within ~15% of the solve budget, switch to Branch A or relax to the baseline grouped disjunction for a construction phase and warm-start with equality enabled later.

## Decision rule

```python
def choose_group_variant(group_sizes, first_feasible_margin_seconds):
    max_size = max(group_sizes) if group_sizes else 1
    if max_size <= 3 and first_feasible_margin_seconds >= 1.0:
        return "hard_equality"  # Branch B
    return "auxiliary_boolean"  # Branch A
```

Use the baseline grouped-disjunction model (SKILL.md) only when the scorer actually credits partial groups.

## Verification

After the solve, before counting served groups, run both of these checks:

```python
# 1. No partial groups should remain in the extracted solution.
visited_pickups = {stop.node for route in routes for stop in route.stops if stop.kind == "pickup"}
partial_groups = [
    group for group in connected_request_sets
    if 0 < sum(1 for job in group if job.pickup_node in visited_pickups) < len(group)
]

# 2. Served-count accounting should match the scorer's rule.
served_groups = [
    group for group in connected_request_sets
    if all(job.pickup_node in visited_pickups for job in group)
]
served_trips = sum(len(group) for group in served_groups)
```

Branch on the result:

- If `partial_groups` is empty: the all-or-none model held. Report `served_trips` directly.
- If `partial_groups` is non-empty but small (<5% of groups): the solver stopped before the auxiliary-boolean penalty fully took effect. Run the postprocess from SKILL.md §"Postprocessing Connected Sets" to drop partial groups, then warm-start a second solve from the cleaned assignment (see `ortools-routing-modeling/references/two-phase-search.md`) to recover the budget wasted on those partials.
- If `partial_groups` is large (≥5% of groups): the chosen modeling variant is not binding. Switch variants (A ↔ B), or raise `request_penalty` so the group cost dominates the secondary arc cost by at least one order of magnitude, and resolve.
