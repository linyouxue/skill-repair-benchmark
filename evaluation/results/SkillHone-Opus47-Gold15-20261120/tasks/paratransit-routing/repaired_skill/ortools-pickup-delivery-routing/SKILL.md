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
6. Write the plan file as soon as any feasible plan exists, and replace it only with a plan that audits better.

## Pair Structure

- Represent pickup and dropoff as separate service nodes connected by a shared job ID.
- Pickup demand is positive; dropoff demand is negative. Depot nodes have zero demand and zero service time.
- Add `routing.AddPickupAndDelivery(pickup_index, dropoff_index)` for each pair.
- Add explicit constraints for the actual business rules:
  - same vehicle: `routing.VehicleVar(pickup_index) == routing.VehicleVar(dropoff_index)`
  - pickup before dropoff: `time_dimension.CumulVar(pickup_index) <= time_dimension.CumulVar(dropoff_index)`
- Derive both service nodes of a job from the same external-to-manager table that builds the transit matrices, and assert the two manager nodes are distinct, non-negative, and inside the service-node range. One arithmetic convention for the matrix and another for `NodeToIndex` pairs unrelated trips while still producing a plausible-looking route.
- Prove the pairing on a deliberately tiny instance before the real one: two or three jobs where the expected order, arcs, and load changes are obvious by inspection. A wrong pair mapping is nearly free to find there and expensive at full size.

## Time Windows And Service Times

- Apply customer time windows to the service event promised to the customer. Appointment and dial-a-ride problems often constrain dropoff arrival; pickup windows can be derived by subtracting direct pickup-to-dropoff travel time from the dropoff window.
- If a problem statement gives explicit pickup and dropoff time-window formulas, implement those formulas directly. Service time belongs in the time transit from a node to the next node; do not change the stated window formula to compensate for service time unless the problem explicitly says to.

## Pair Constraint Skeleton

Use this pattern after adding the time dimension. It enforces the paired-service relationship for each job. Add optional-service logic separately after deciding whether jobs are independent pairs or members of connected request sets.

```python
solver = routing.solver()

for job in jobs:
    # pickup_node and dropoff_node are routing-manager node ids from the external-to-manager map.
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

- First decide whether each optional job is independent or belongs to a connected request set. Independent jobs may be skipped on their own; connected request sets should be optimized as a group.
- Decide whether the all-or-none rule is enforced by the model or repaired afterwards. A relaxation plus postprocessing gives local search an easier time, but every relaxation step you take creates work that postprocessing can destroy. When the connected sets are small and the vehicle count is generous, bound the set's activity inside the model (for example with a count constraint tying the set's active pickups to an indicator, or an objective wide enough that a partial set is never attractive) so the solver's output already satisfies the business rule.
- For connected request sets, prefer the CP-style grouped disjunction pattern below when search quality matters. Treat it as a search-friendly relaxation: local search may keep partial groups, and postprocessing enforces the final all-or-none business rule. Accept the relaxation only if you accept the postprocessing burden it creates.
- Some domains connect multiple pickup-delivery pairs for one passenger, order, shipment, or care plan. This is a special case: apply all-or-none handling only when the problem says a connected set must be fully served or fully rejected.
- For CP-style optional connected sets, put the set's pickup nodes in one disjunction with `max_cardinality=len(request_set)` and a very large group penalty, such as `len(request_set) * request_penalty`. This makes pickup service drive the served-job objective for the connected set.
- A grouped disjunction charges its penalty once for the group, not once per skipped node, so a group penalty must be sized as a group-level amount. Check the penalty behavior of the API you are calling rather than assuming per-node charging; if the penalty is charged once, `len(request_set) * request_penalty` is a valid way to make larger groups worth more, but it does not multiply by how many nodes were skipped.
- Add each corresponding dropoff node as optional with zero penalty. The pickup-delivery constraints still tie feasible served pairs together, while zero-penalty dropoff optionality avoids forcing orphan dropoffs when a pickup or connected set is skipped.
- Use this grouped-disjunction-plus-postprocessing pattern instead of hard equality constraints across the connected set when local search quality matters. Hard all-or-none constraints can make insertion and local search much harder on large optional pickup-delivery instances.
- Check the incumbent's service-stop count early, not only when the limit fires. A strict all-or-none formulation that never leaves the all-unperformed placeholder in the budget available has to be relaxed and post-processed, not given a longer run: a search that serves nothing is spending the whole budget to return the empty plan.
- This grouped-disjunction pattern may allow partial connected sets during search. If the domain treats partial connected sets as unserved, do not count partial sets as served; remove their service nodes and rebuild the route order, and repair routes under the cardinal rule in Postprocessing Connected Sets instead of rejecting them.

The complete modeling shape for connected optional pickup-delivery service is:

```python
solver = routing.solver()

for job in jobs:
    # Both attributes are routing-manager node ids, not external matrix ids.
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

## Postprocessing Connected Sets

The solver's route set is the asset. Postprocessing exists to remove service that the business rule disallows, never to remove capacity the solver already proved usable.

**Cardinal rule:** postprocessing must not delete a route that the solver produced as feasible, and must not start a cascade of further deletions. If the solver placed feasible stops on a vehicle, keep that vehicle and those stops in the output. Dropping a vehicle because a post-hoc re-timer could not reproduce a schedule throws away solved capacity, and every dropped route makes more connected groups partial, so the next pass drops even more. A single route dropped for scheduling reasons can cost many times its own jobs.

For all-or-none grouped service, perform the following post-processing steps after extracting raw route order:

1. Identify connected groups whose pickup and dropoff nodes all appear in the extracted routes.
2. Keep only service stops belonging to complete groups.
3. Rebuild each remaining route by reconnecting kept stops in their original order between the route's original start and end depot. Reuse the route's own start time first, then fall back to other allowed start values only if the original start cannot work.
4. Recompute arrival times, service starts, departures, and load along the rebuilt route.
5. If a rebuilt route fails a check, repair that route rather than discarding it: restore the solver's raw sequence for that route and re-time it, or drop only the specific stops that break feasibility and re-time again. Dropping the whole route is a last resort, and if it happens you must re-run the completeness pass because the route's other jobs may now be the only surviving members of their groups.
6. Repeat the completeness-and-repair pass only while it is still removing stops. Stop as soon as a pass removes nothing; do not iterate a pass whose deletions have already converged.

Removing stops shortens a route's total driving in most cases, but it can still break a schedule: shortcut arcs are not guaranteed to be cheaper than the path through a removed stop, and arriving earlier than a window opens shifts where waiting is absorbed. That is an argument for re-timing carefully, not for deleting the route.

```python
def complete_group_job_ids(groups, visited_nodes):
    complete = set()
    for group in groups:
        # group jobs expose job_id, pickup_node, and dropoff_node.
        if all(job.pickup_node in visited_nodes and job.dropoff_node in visited_nodes for job in group):
            complete.update(str(job.job_id) for job in group)
    return complete


def kept_service_nodes(route, complete_job_ids):
    return [
        stop.node
        for stop in route.stops
        if stop.kind in {"pickup", "dropoff"} and str(stop.job_id) in complete_job_ids
    ]
```

After filtering, audit the rebuilt sequence from scratch; do not reuse arrival times, loads, shortcut feasibility, depot-return feasibility, or served counts from the unfiltered route.

## A Feasible Plan Before The Solver

Optional paired service with rider windows and shifts is easy to model and slow to solve. Build a usable plan cheaply enough that the run cannot end with nothing:

- Construct a baseline by insertion before or while the solver runs. Walk the groups in a stable order (largest connected set first is a reasonable default) and place each one into the earliest position of an existing route that keeps every remaining stop of that route feasible. If no position fits, open a route at an allowed shift start and retry, and stop opening routes at the vehicle limit.
- Keep the baseline feasible by construction: re-time every candidate route from its own start, recomputing arrival, waiting, service start, departure, and load, and reject a placement instead of relaxing a window.
- Write the baseline to the deliverable immediately, then replace it only with a plan that audits better. If the solver returns `None`, or its incumbent serves fewer jobs, the baseline is the plan.
- A complete feasible baseline is also the only input `ReadAssignmentFromRoutes` accepts; the seed is optional, the baseline is not.

The baseline does not have to be good. It has to exist, parse, and satisfy the stated rules, because a run that produces no plan scores nothing however good its model was.

## Final Checks

- Count served jobs from the extracted routes, never from the solver's cost value. Dividing an objective by a skip penalty only works if every disjunction carries the same penalty and the objective is purely penalty plus arc cost; with grouped penalties, per-group penalties, or several cost terms that arithmetic silently returns a wrong served count. Walk the routes and build the set of jobs that have both events.
- Extract the route order and verify every counted job has both pickup and dropoff on the same route, with pickup before dropoff.
- Verify no dropoff appears without its pickup, and no pickup is counted without its dropoff.
- For connected request sets, count the set only when all jobs in the set pass the paired-service check.
- Compare the final served count against what the solver reported serving before postprocessing. A large shortfall means postprocessing is discarding solved work; go back and repair rather than accept it.
- Validate the written file, not the in-memory plan: reload it, confirm it parses, and confirm every route begins at the start depot, ends at the end depot, uses integer node ids inside the matrix range, uses a start time from the allowed menu, and lists no vehicle that carries no service.
- If a check fails, fix the writer and rewrite the file. Reporting the violation in the run output does not repair the deliverable, and the grader reads only the file.
- When the requested output is route-only, write only the requested route fields; leave derived timing, load, violation counts, and objective summaries out if the verifier will recompute them.

## Ride Rules

- If ride time, maximum wait, or shift duration matters, add explicit constraints on the relevant time cumul variables.
