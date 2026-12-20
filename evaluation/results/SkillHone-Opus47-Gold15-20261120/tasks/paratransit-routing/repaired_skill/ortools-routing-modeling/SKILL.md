---
name: ortools-routing-modeling
description: Build OR-Tools RoutingModel vehicle-routing models with transit matrices, dimensions, capacity constraints, time windows, optional visits, invalid-arc handling, search parameters, and route extraction.
---

# OR-Tools Routing Modeling

Use this skill for vehicle-routing models built with `ortools.constraint_solver.pywrapcp.RoutingModel`.

## Modeling Flow

1. Normalize integer data and map external nodes to routing-manager nodes.
2. Build transit, cost, and demand matrices or vectors before registering callbacks.
3. Add time and capacity dimensions, including vehicle start/end ranges and span limits.
4. Add problem-specific visits, time windows, optional-node penalties, and pairing constraints.
5. Solve with an internal time limit, extract ordered routes, then audit them independently before reporting.

## Data And Indexing

- Convert travel times, service times, demands, and time bounds to integers before registering callbacks or transit matrices. Avoid floats and `NaN`; OR-Tools can silently treat bad values as usable arcs.
- Assert that matrix dimensions, node counts, vehicle counts, and declared record counts agree before building the model. Shape mistakes often produce plausible but meaningless routes.
- Keep a clear distinction between external node IDs, routing manager node IDs, and internal routing indices. Convert with `manager.NodeToIndex(node)` and `manager.IndexToNode(index)`.
- When vehicles need distinct starts or ends but the input has shared depots, copy the depot into one internal start node and one internal end node per vehicle. Prefer these internal depot copies over reusing the same shared depot node for every vehicle, then map the copies back to the shared external depot IDs when reporting.
- A common cloned-depot layout is: solver job nodes first, then one start depot per vehicle, then one end depot per vehicle. External shared depot IDs can be stripped from the job matrix and restored only when reporting.
- Treat negative, missing, or sentinel travel times as invalid arcs. Either forbid them with explicit constraints or give them a prohibitive transit cost and reject any final route that uses them. Choose invalid-arc sentinels large enough to dominate feasible legs, but small enough to avoid integer overflow when service times and route spans are added.
- For static integer data, prefer precomputed `RegisterTransitMatrix` and `RegisterUnaryTransitVector` calls over Python callbacks. Routing callbacks are called very often during local search and can consume solve time on large instances.

When an input matrix has one shared start depot and one shared end depot, but the routing model needs one start and end node per vehicle, build an internal matrix with cloned depots:

```python
def clone_depots_matrix(external, job_nodes, num_vehicles, start_depot, end_depot, invalid_cost):
    num_jobs = len(job_nodes)
    start_nodes = list(range(num_jobs, num_jobs + num_vehicles))
    end_nodes = list(range(num_jobs + num_vehicles, num_jobs + 2 * num_vehicles))
    matrix = [[invalid_cost] * (num_jobs + 2 * num_vehicles) for _ in range(num_jobs + 2 * num_vehicles)]

    for i, ext_i in enumerate(job_nodes):
        for j, ext_j in enumerate(job_nodes):
            matrix[i][j] = external[ext_i][ext_j]
        for end in end_nodes:
            matrix[i][end] = external[ext_i][end_depot]

    for start in start_nodes:
        for j, ext_j in enumerate(job_nodes):
            matrix[start][j] = external[start_depot][ext_j]
    for vehicle in range(num_vehicles):
        matrix[start_nodes[vehicle]][end_nodes[vehicle]] = 0
    return matrix, start_nodes, end_nodes
```

## Node Spaces And One Mapping

Three different node identities appear in every model, and confusing them is the most common way to get a model that returns no solution instead of an error:

- external node id: the index used by the input matrix, the time windows, and the requested output;
- routing-manager node id: the id inside the `RoutingIndexManager` layout, which is what `manager.NodeToIndex` accepts;
- routing index: the object OR-Tools hands back from `NextVar`, `Start`, and `End`.

Build one table from manager node to external id at construction time and derive the transit matrices, the window lookups, the pairing constraints, and the output conversion from that table alone. Cloned depots shift the manager layout away from the external ids, so arithmetic written once for the matrix and again for `NodeToIndex` (`+1`, `+n`, `2n+1`) is a mapping bug waiting to happen; write the mapping once.

`NodeToIndex` does not validate its argument. An id outside the manager's node range is not rejected with an exception: it returns an arbitrary index, and it returns `-1` for a node that is used as a vehicle end. A mapping mistake therefore surfaces as an unsolvable or nonsensical model rather than a traceback, so assert the mapping before solving and convert output through it instead of recomputing ids with arithmetic.

```python
# One table per node space: external_of[i] is the input-matrix id of manager node i.
external_of = (
    [1 + i for i in range(job_count)]                       # service nodes, in layout order
    + [1 + job_count + i for i in range(job_count)]
    + [start_depot] * num_vehicles
    + [end_depot] * num_vehicles
)

assert manager.GetNumberOfNodes() == len(external_of)
for node in range(2 * job_count):                          # round-trip the service nodes
    assert manager.IndexToNode(manager.NodeToIndex(node)) == node

time_matrix = [
    [int(travel[external_of[i]][external_of[j]] + service[external_of[i]])
     for j in range(len(external_of))]
    for i in range(len(external_of))
]
```

The layout in that snippet is an example, not a rule. Whatever external ids the input uses, put them into `external_of` in the order the manager numbers its nodes, then check the result: print `external_of[manager.IndexToNode(index)]` next to the solver's departure time for the first stops of one vehicle and confirm the node order and arc costs match the input.

## Dimensions

- Put travel time plus service time at the departing node in the time transit. Then `Time.CumulVar(index)` is the arrival or service-start time, and departure is `arrival + service_time`.
- Derive the time horizon from the data, including latest time windows, service time, travel time, and slack. Avoid arbitrary horizons that are too tight for waiting/service or so large that invalid-arc penalties become usable.
- Choose `fix_start_cumul_to_zero` deliberately. Use `False` when vehicle start times or shifts may vary; use start time windows or allowed start values instead.
- Set each vehicle start/end cumul through `routing.Start(vehicle)` and `routing.End(vehicle)`, especially when depots are cloned or shared.
- If shifts may start from a discrete menu, apply allowed values to each vehicle start cumul after setting its broad time-window range.
- Use span upper bounds for route-duration or shift-length limits.
- For capacity, use a unary demand callback and no slack. With OR-Tools dimensions, the load cumul at a node often represents load before applying that node's demand, so audit route loads from the ordered node sequence when checking or exporting a solution.

Apply ordinary visit time windows directly to the node's time cumul:

```python
for node, (window_low, window_high) in time_windows.items():  # node is a routing-manager node id
    index = manager.NodeToIndex(node)
    time_dim.CumulVar(index).SetRange(int(window_low), int(window_high))
```

For top-of-hour shift starts inside an operating window, generate the allowed start values and apply them to each vehicle start cumul:

```python
def possible_shift_start_times(operating_window, shift_duration, step_minutes=60):
    start, end = operating_window
    return [
        minute
        for minute in range(0, 24 * 60 + 1, step_minutes)
        if start <= minute <= end - shift_duration
    ]

shift_starts = possible_shift_start_times(operating_window, shift_duration)
for vehicle in range(num_vehicles):
    time_dim.CumulVar(routing.Start(vehicle)).SetRange(*operating_window)
    time_dim.CumulVar(routing.End(vehicle)).SetRange(*operating_window)
    time_dim.CumulVar(routing.Start(vehicle)).SetValues(shift_starts)
    time_dim.SetSpanUpperBoundForVehicle(shift_duration, vehicle)
    routing.AddVariableMinimizedByFinalizer(time_dim.CumulVar(routing.Start(vehicle)))
    routing.AddVariableMaximizedByFinalizer(time_dim.CumulVar(routing.End(vehicle)))
```

## Optional Visits And Objectives

- Use `AddDisjunction` for optional nodes and choose penalties so the primary objective dominates secondary route costs.
- If optional visits are part of the model, scale skip penalties so they reflect the stated priority relative to travel or duration costs.
- When the public objective is to maximize served visits or jobs, model that as large skip penalties, then add a small positive arc cost such as travel time or travel-plus-service time as a secondary tie-breaker. A purely zero-cost served-route objective can give local search too little gradient to improve route structure.
- Keep the skip penalty very large: one additional served job should dominate any plausible secondary travel or service-time difference.
- You can use separate callbacks for optimization cost and time feasibility. The time dimension should enforce travel and service propagation, while the arc-cost callback can use scaled travel or travel-plus-service costs for search guidance.

## Compact Matrix Model Skeleton

Use this shape for large matrix-based routing models with cloned depots, time propagation, capacity, a secondary travel-cost objective, and a bounded local search. Add problem-specific visits, disjunctions, and time windows after creating the dimensions.

```python
from ortools.constraint_solver import pywrapcp, routing_enums_pb2

start_nodes = list(range(job_node_count, job_node_count + num_vehicles))
end_nodes = list(range(job_node_count + num_vehicles, job_node_count + 2 * num_vehicles))
manager = pywrapcp.RoutingIndexManager(num_solver_nodes, num_vehicles, start_nodes, end_nodes)
routing = pywrapcp.RoutingModel(manager)

nodes_from_indices = [manager.IndexToNode(index) for index in range(manager.GetNumberOfIndices())]
time_matrix = [
    [int(travel_times[i][j] + service_times[i]) for j in nodes_from_indices]
    for i in nodes_from_indices
]
cost_matrix = [
    [int(arc_costs[i][j]) for j in nodes_from_indices]
    for i in nodes_from_indices
]
time_cb = routing.RegisterTransitMatrix(time_matrix)
cost_cb = routing.RegisterTransitMatrix(cost_matrix)
routing.SetArcCostEvaluatorOfAllVehicles(cost_cb)
routing.AddDimension(time_cb, waiting_slack, time_horizon, False, "Time")
time_dim = routing.GetDimensionOrDie("Time")

demand_cb = routing.RegisterUnaryTransitVector([int(demands[node]) for node in nodes_from_indices])
routing.AddDimensionWithVehicleCapacity(demand_cb, 0, vehicle_capacities, True, "Capacity")

params = pywrapcp.DefaultRoutingSearchParameters()
params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.AUTOMATIC
params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GENERIC_TABU_SEARCH
params.time_limit.seconds = int(search_limit_seconds)
params.log_search = True
solution = routing.SolveWithParameters(params)
```

## Search And Extraction

- Use a constructive first-solution strategy that matches the structure of the problem, then a local-search metaheuristic for improvement.
- For large optional pickup-delivery or dial-a-ride style models, `AUTOMATIC` is a strong first-solution default, and `GENERIC_TABU_SEARCH` is often a good local-search metaheuristic for escaping local minima. Avoid assuming that simple arc-based constructors such as `PATH_CHEAPEST_ARC` will work well on heavily constrained optional-service instances.
- If the objective is mostly served-count based, give local search a secondary route-quality signal through the arc-cost evaluator, such as scaled travel time or travel-plus-service time. Keep skip penalties large enough that the secondary cost cannot outweigh serving one more job.
- If the task states a search or solver time limit, pass that limit to the OR-Tools search parameters and reserve time for extraction, auditing, and writing outputs. Do not silently expand the limit for solution quality.
- If no task-specific search limit is given, size the limit from the wall clock you actually have, measured rather than assumed, and leave a fixed reserve at the end for postprocessing, auditing, and writing the output. Do not fall back on a stock fraction such as "one third of the available time" without checking what your own model costs: on a large optional instance the build and the first solution alone can consume a substantial share of that, and the fraction then quietly becomes a much smaller real search than you intended.
- For maximize-served objectives, assume the incumbent is still improving when the limit fires. That class of objective improves in many small steps and rarely plateaus, so stopping early usually costs served units directly. Spend the budget, keep the incumbent, and reserve only the fixed tail.
- Calibrate the limit against first-solution latency before committing to it. A large optional model can spend a substantial slice of its budget before the first feasible solution appears, and if the limit expires first, `SolveWithParameters` returns `None` and leaves you with nothing to report. Measure the time to the first solution on a short probe, then set the real limit well above it. The first logged solution may be the all-unperformed placeholder at penalty-sum cost; that is not a result.
- Long OR-Tools searches can look idle to command runners. If a solve may run near a per-command idle timeout, enable lightweight progress output such as `search_parameters.log_search = True`, run Python unbuffered, or print flushed progress before and after the solve.
- Before starting another long solve, check that enough wall-clock time remains to finish the solve, extract the incumbent, audit the route sequence, and write the requested output. A lower-quality audited output is usually better than timing out with no final report.
- For long searches, consider collecting incumbent `NextVar`, route start/end cumul vars, and `CostVar`; keep the best collected solution by cost if the final return value is unavailable or inconvenient to extract.
- Extract routes by following `NextVar` from each vehicle start to end, then pass the ordered stops to an independent audit/reporting step.
- Convert extracted routing indices back to external ids through the same table that built the matrix, before auditing or writing output. Auditing raw routing indices against the input matrix silently compares the wrong nodes.
- Read the incumbent's content, not just whether the call returned something. An incumbent at the sum of all skip penalties with zero service stops is the empty plan, not progress: change the model (relax the optional-service penalty structure, widen a horizon that is clipping service, add a constructive seed) rather than rerunning with different flags.
- When a reduced-size or relaxed probe solves and the full model returns `None`, the two models differ. Compare their construction: node maps, matrix sentinel values, window and horizon arithmetic, vehicle start and end lists, capacity vectors. Search settings almost never turn an inconsistent model into a feasible one, so diff the two models instead of copying settings between them, and have the probe call the pipeline's own builder rather than re-implementing it.
- `ReadAssignmentFromRoutes` is not a way to seed a partial plan. It takes complete per-vehicle sequences of service nodes in manager node ids; sequences containing depot nodes are rejected as "index ... used multiple times", and partial or empty routes are rejected whenever the model has mandatory nodes. Use it only with a complete feasible plan and check that the returned assignment is not `None` before calling `SolveFromAssignmentWithParameters`.
- Keep a route whenever it has at least one service stop. A vehicle the solver chose to dispatch with service on it is solved capacity, and dropping it during extraction or reporting silently lowers the served count. Treat any empty-output route as a reason to check the model, not to squeeze the plan further.
- Derive served counts and objective summaries from the extracted routes, not from decoding the solver's objective value against the penalty constants. Cost arithmetic only reproduces a served count when every penalty is identical and no other cost term contributes; mixed or grouped penalties make it wrong without any warning.

## Output And Iteration Budget

The requested file is the deliverable. A missing, unparsable, or schema-wrong file scores nothing regardless of how good the model was, so order the work around producing it.

- Write the deliverable as soon as the input is parsed, using the cheapest shape the schema allows (for a route list, an empty `routes` array when the format permits one), then rewrite it whenever a result improves on what is already on disk. Write through a temporary file and `os.replace` so a crash or a reader never sees half a JSON document.
- Put the last write in a `finally:` block around the solve. An exception, a bug in the audit, or `SolveWithParameters` returning `None` must still leave the best audited plan you had.

```python
def write_json_atomic(path, payload):
    directory = os.path.dirname(path) or "."
    with tempfile.NamedTemporaryFile("w", dir=directory, delete=False) as handle:
        json.dump(payload, handle)
    os.replace(handle.name, path)

routes = []
write_json_atomic(output_path, {"routes": routes})   # parseable deliverable exists from here on
try:
    routes = build_and_solve_and_audit()             # whatever plan the run can defend
finally:
    write_json_atomic(output_path, {"routes": routes})
```

- Reload the file from disk after writing and validate it with a checker that shares no code with the model: exact field names, integer rather than float types, the first and last node of every sequence, start times inside the allowed menu, only the fields the schema names, and no vehicle listed without service. One renamed field costs every schema check downstream.
- Audit against the raw input rather than against the solver's own numbers: recompute arrivals, waiting, departures, loads, windows, shift length, and served jobs from the node order. Range-check every node id against the matrix before indexing it, and catch the failure per route so a bad route is dropped from the plan instead of aborting the audit; an audit that crashes leaves no file at all, which is strictly worse than a file with a few known-bad routes.

```python
def check_node_range(sequence, node_count):
    for node in sequence:
        if isinstance(node, bool) or not isinstance(node, int) or not 0 <= node < node_count:
            raise ValueError(f"node {node!r} outside 0..{node_count - 1}")
```

- Budget in tool calls as well as seconds. Agent harnesses commonly cap iterations or tool calls, and that cap binds long before a long solve does. Lay the run out as: read the specification and one compact data summary, write one pipeline script, smoke-test it at a size that finishes in seconds, run it once at the intended size, audit, write, and verify the file on disk.
- Prefer one script with flags (size, time limit, relaxation) over a family of one-off diagnostic files, so each configuration costs one command rather than a new file plus a run. Edit the script in place instead of generating patch scripts: a write-patch step followed by a run-patch step costs twice the calls and hides the current state of the model.
- Do not park the deliverable in a background job. A solve still running when the budget ends produces nothing, and a background launch can fail on its own; if a background run is worth doing, write the best foreground plan first and harvest the job only if it comes back.
- Do not replace a working construction with a rewrite to chase a defect: fix the mapping or constraint that differs and keep the parts the smoke test already proved.
