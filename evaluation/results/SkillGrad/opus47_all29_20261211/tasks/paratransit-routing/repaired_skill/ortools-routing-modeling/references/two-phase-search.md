# Two-Phase Search With Warm-Start

Use when the task hands you a wall-clock solve budget and one of:

- the instance is large (hundreds of optional pickup-delivery pairs or more);
- connected groups require all-or-none postprocessing that may delete search progress;
- the first first-solution strategy you try reaches its first feasible later than ~15% of the budget.

Goal: split the budget into a construction phase (~50–60%) that guarantees a feasible incumbent, and an improvement phase (~35–45%) warm-started from that incumbent via `ReadAssignmentFromRoutes`. Reserve ~5–10% for extraction, audit, and writing.

## Core two-phase template

```python
from ortools.constraint_solver import pywrapcp, routing_enums_pb2

TOTAL = int(total_search_seconds)
PHASE1 = int(TOTAL * 0.55)
PHASE2 = int(TOTAL * 0.40)
# remaining ~5% stays for extract + audit + write

# --- Phase 1: construct ---
params1 = pywrapcp.DefaultRoutingSearchParameters()
params1.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.AUTOMATIC
params1.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GENERIC_TABU_SEARCH
params1.time_limit.seconds = PHASE1
params1.log_search = True

t0 = time.monotonic()
assignment1 = routing.SolveWithParameters(params1)
phase1_elapsed = time.monotonic() - t0

if assignment1 is None:
    raise RuntimeError("phase 1 produced no feasible solution")

phase1_routes = extract_routes(routing, manager, assignment1)  # list[list[int]]
```

## Branch A — First feasible arrived on time, no all-or-none rule

Warm-start directly from the phase-1 routes.

```python
initial = routing.ReadAssignmentFromRoutes(phase1_routes, True)
params2 = pywrapcp.DefaultRoutingSearchParameters()
params2.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GENERIC_TABU_SEARCH
params2.time_limit.seconds = PHASE2
params2.log_search = True
assignment2 = routing.SolveFromAssignmentWithParameters(initial, params2)
final_routes = extract_routes(routing, manager, assignment2 or assignment1)
```

## Branch B — All-or-none connected groups apply

Postprocess phase-1 to drop partial groups, then warm-start from the cleaned feasible routes. This recovers budget that search spent on partial groups by seeding phase 2 with a solution that already respects the scoring rule.

```python
from your_project import drop_partial_groups_from_routes  # see pickup-delivery SKILL

cleaned_routes = drop_partial_groups_from_routes(phase1_routes, connected_request_sets)

# Re-audit the cleaned routes (windows, span, capacity, depot return) before
# seeding — ReadAssignmentFromRoutes does not revalidate business rules.
assert audit_routes(cleaned_routes, routing, manager, time_dim), "cleaned routes infeasible"

initial = routing.ReadAssignmentFromRoutes(cleaned_routes, True)
params2 = pywrapcp.DefaultRoutingSearchParameters()
params2.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GENERIC_TABU_SEARCH
params2.time_limit.seconds = PHASE2
assignment2 = routing.SolveFromAssignmentWithParameters(initial, params2)
final_routes = extract_routes(routing, manager, assignment2 or assignment1)
```

## Branch C — Phase-1 first-feasible arrived late (> 15% of PHASE1)

The constructor is the bottleneck, not the local search. Rebuild the model (or reset parameters) and try a cheaper or alternative first-solution strategy for phase 2 with the phase-1 routes as a hint. If phase 1 did not finish feasible, do not warm-start — restart cold with a different constructor.

```python
if phase1_elapsed > 0.15 * PHASE1 or assignment1 is None:
    params2 = pywrapcp.DefaultRoutingSearchParameters()
    # Try a different constructor on restart; order by cheapness for the instance.
    params2.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    params2.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GENERIC_TABU_SEARCH
    params2.time_limit.seconds = PHASE2
    if assignment1 is not None:
        initial = routing.ReadAssignmentFromRoutes(phase1_routes, True)
        assignment2 = routing.SolveFromAssignmentWithParameters(initial, params2)
    else:
        assignment2 = routing.SolveWithParameters(params2)
    final_routes = extract_routes(routing, manager, assignment2 or assignment1)
```

Alternative constructors to try in order on heavily-constrained PDPTW: `PATH_CHEAPEST_ARC` → `PARALLEL_CHEAPEST_INSERTION` → `AUTOMATIC` → `CHRISTOFIDES`. If your phase-1 default was `AUTOMATIC`, phase 2 should pick the next unseen one.

## Decision rule

```python
def pick_phase2_branch(assignment1, phase1_elapsed, phase1_budget, uses_all_or_none):
    if assignment1 is None or phase1_elapsed > 0.15 * phase1_budget:
        return "C"  # constructor bottleneck
    if uses_all_or_none:
        return "B"  # postprocess then warm-start
    return "A"      # plain warm-start
```

## Verification

After phase 2, before writing the output:

```python
final_assignment_cost = compute_route_cost(final_routes, routing, manager)
phase1_cost = compute_route_cost(phase1_routes, routing, manager)
served_final = count_served_jobs(final_routes, connected_request_sets, all_or_none=uses_all_or_none)
served_phase1 = count_served_jobs(phase1_routes, connected_request_sets, all_or_none=uses_all_or_none)
```

Branch on the result:

- `served_final >= served_phase1` and `final_assignment_cost <= phase1_cost`: phase 2 helped. Report `final_routes`.
- `served_final < served_phase1` (phase 2 regressed on the scored metric): phase 2 optimized the raw objective but lost served groups. Report `phase1_routes` (postprocessed if Branch B) instead, and record the regression — the next iteration should raise the skip penalty or switch to a stronger all-or-none model (see `ortools-pickup-delivery-routing/references/all-or-none-groups.md`).
- Phase 2 returned `None`: warm-start failed to improve within the budget. Report `phase1_routes`; verify the warm-start seed was actually accepted by checking `routing.ReadAssignmentFromRoutes(...)` returned non-None before `SolveFromAssignmentWithParameters`.
- Time budget exceeded during phase 2: kill the solve at the per-phase limit; prefer the last incumbent over no output.
