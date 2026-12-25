#!/usr/bin/env python3
"""Paratransit routing solver using OR-Tools RoutingModel.

Objective: maximize served trips subject to all-or-none per passenger grouping.
"""
import json
import sys
import time
import numpy as np
from ortools.constraint_solver import pywrapcp, routing_enums_pb2

# ---------------------------------------------------------------------------
# Config
INVALID_COST = 1_000_000
TIME_HORIZON = 1500          # cumul dimension horizon (allows late-exp trips to be modeled)
LATEST_END = 1320            # routes must end by this time
SHIFT_LEN = 480
SHIFT_STARTS = list(range(300, 841, 60))  # 300,360,...,840
SEARCH_SECONDS = int(sys.argv[1]) if len(sys.argv) > 1 else 300

# ---------------------------------------------------------------------------
# Load data
print("Loading data...", flush=True)
with open("/root/instance_config.json") as f:
    cfg = json.load(f)
with open("/root/requests.json") as f:
    passengers = json.load(f)
m_ext = np.loadtxt("/root/t_matrix.csv", delimiter=",", dtype=int)

N_TRIPS = cfg["nb_trips"]
N_VEH = cfg["nb_vehicles"]
CAP = cfg["vehicle_capacity"]
TW = cfg["time_window_width"]
assert m_ext.shape == (2 * N_TRIPS + 2, 2 * N_TRIPS + 2)

# Flatten trips in passenger-file order, then trip-list order
flat_trips = []  # list of dicts with keys: pid, trip_id, pickup_srv, dropoff_srv, exp, pax, set_idx
for pid_idx, p in enumerate(passengers):
    for t in p["trips"]:
        flat_trips.append({
            "pid_idx": pid_idx,
            "passenger_id": p["passenger_id"],
            "trip_id": t["trip_id"],
            "pickup_srv": int(t["pickup_service_time"]),
            "dropoff_srv": int(t["dropoff_service_time"]),
            "exp": int(t["expected_arrival_time"]),
            "pax": int(t["passenger_count"]),
        })
assert len(flat_trips) == N_TRIPS

# External node mapping: 0=start depot, 1..n = pickups, n+1..2n = dropoffs, 2n+1 = end depot
EXT_START = 0
EXT_END = 2 * N_TRIPS + 1
def ext_pickup(i): return 1 + i
def ext_dropoff(i): return 1 + N_TRIPS + i

# ---------------------------------------------------------------------------
# Solver node layout:
#   0..n-1       : pickups       -> ext node 1..n
#   n..2n-1      : dropoffs      -> ext node n+1..2n
#   2n..2n+V-1   : start clones  -> ext node 0
#   2n+V..2n+2V-1: end clones    -> ext node 2n+1
NUM_SOLVER = 2 * N_TRIPS + 2 * N_VEH
PICKUP = lambda i: i
DROPOFF = lambda i: N_TRIPS + i
START_CLONE = lambda v: 2 * N_TRIPS + v
END_CLONE = lambda v: 2 * N_TRIPS + N_VEH + v

# Map solver index -> external node
solver_to_ext = [0] * NUM_SOLVER
for i in range(N_TRIPS):
    solver_to_ext[PICKUP(i)] = ext_pickup(i)
    solver_to_ext[DROPOFF(i)] = ext_dropoff(i)
for v in range(N_VEH):
    solver_to_ext[START_CLONE(v)] = EXT_START
    solver_to_ext[END_CLONE(v)] = EXT_END

# Service time per solver node (for adding to outgoing transit)
service_time = [0] * NUM_SOLVER
for i, t in enumerate(flat_trips):
    service_time[PICKUP(i)] = t["pickup_srv"]
    service_time[DROPOFF(i)] = t["dropoff_srv"]

# Demand per solver node
demand = [0] * NUM_SOLVER
for i, t in enumerate(flat_trips):
    demand[PICKUP(i)] = t["pax"]
    demand[DROPOFF(i)] = -t["pax"]

# Build integer time matrix (with service at source) for solver nodes
print("Building time matrix...", flush=True)
time_mat = [[INVALID_COST] * NUM_SOLVER for _ in range(NUM_SOLVER)]
for i in range(NUM_SOLVER):
    ei = solver_to_ext[i]
    s_i = service_time[i]
    for j in range(NUM_SOLVER):
        ej = solver_to_ext[j]
        # Disallow going to start clones or from end clones
        if 2 * N_TRIPS <= j < 2 * N_TRIPS + N_VEH:  # j is a start clone
            continue
        if 2 * N_TRIPS + N_VEH <= i < 2 * N_TRIPS + 2 * N_VEH:  # i is an end clone
            continue
        if i == j:
            continue
        val = m_ext[ei, ej]
        if val < 0:
            continue
        time_mat[i][j] = int(val) + s_i

# Arc cost: just the travel time (scaled down to help search)
# Precompute cost matrix same as time_mat
# (we use time_mat as both time and cost evaluator)

# ---------------------------------------------------------------------------
# Build routing model
print("Building routing model...", flush=True)
starts = [START_CLONE(v) for v in range(N_VEH)]
ends = [END_CLONE(v) for v in range(N_VEH)]
manager = pywrapcp.RoutingIndexManager(NUM_SOLVER, N_VEH, starts, ends)
routing = pywrapcp.RoutingModel(manager)

# Register time matrix as transit callback
time_cb_idx = routing.RegisterTransitMatrix(time_mat)
routing.SetArcCostEvaluatorOfAllVehicles(time_cb_idx)

# Time dimension
routing.AddDimension(time_cb_idx, TIME_HORIZON, TIME_HORIZON, False, "Time")
time_dim = routing.GetDimensionOrDie("Time")

# Capacity dimension
demand_cb_idx = routing.RegisterUnaryTransitVector(demand)
routing.AddDimensionWithVehicleCapacity(demand_cb_idx, 0, [CAP] * N_VEH, True, "Capacity")

# Shift starts and spans
for v in range(N_VEH):
    s_idx = routing.Start(v)
    e_idx = routing.End(v)
    # Start cumul = shift start time (one of SHIFT_STARTS)
    time_dim.CumulVar(s_idx).SetRange(SHIFT_STARTS[0], SHIFT_STARTS[-1])
    time_dim.CumulVar(s_idx).SetValues(SHIFT_STARTS)
    # End cumul <= 1320
    time_dim.CumulVar(e_idx).SetRange(SHIFT_STARTS[0], LATEST_END)
    # Shift length <= 480
    time_dim.SetSpanUpperBoundForVehicle(SHIFT_LEN, v)
    # Encourage tight starts/ends
    routing.AddVariableMinimizedByFinalizer(time_dim.CumulVar(s_idx))
    routing.AddVariableMinimizedByFinalizer(time_dim.CumulVar(e_idx))

# Pickup / dropoff windows
for i, t in enumerate(flat_trips):
    exp = t["exp"]
    p_sol = PICKUP(i)
    d_sol = DROPOFF(i)
    p_idx = manager.NodeToIndex(p_sol)
    d_idx = manager.NodeToIndex(d_sol)
    direct = m_ext[ext_pickup(i), ext_dropoff(i)]
    assert direct >= 0, f"Trip {i} has invalid direct arc"
    # Pickup window
    p_low = max(0, exp - TW - int(direct))
    p_high = max(p_low, exp - int(direct))
    # Dropoff window
    d_low = max(0, exp - TW)
    d_high = exp
    time_dim.CumulVar(p_idx).SetRange(p_low, p_high)
    time_dim.CumulVar(d_idx).SetRange(d_low, d_high)

# Pickup-delivery pairs
for i in range(N_TRIPS):
    p_idx = manager.NodeToIndex(PICKUP(i))
    d_idx = manager.NodeToIndex(DROPOFF(i))
    routing.AddPickupAndDelivery(p_idx, d_idx)
    routing.solver().Add(routing.VehicleVar(p_idx) == routing.VehicleVar(d_idx))
    routing.solver().Add(time_dim.CumulVar(p_idx) <= time_dim.CumulVar(d_idx))

# Disjunctions (optional visits) with penalty.
# Soft grouping: each passenger's pickups go in ONE disjunction with
# max_cardinality = len(set) and penalty = len(set)*PENALTY. Dropoffs are
# individual zero-penalty disjunctions (controlled by pickup-delivery pairing).
# Postprocess will drop any partial-group trips to enforce all-or-none.
PENALTY = 100_000

pid_to_trip_indices = {}
for i, t in enumerate(flat_trips):
    pid_to_trip_indices.setdefault(t["pid_idx"], []).append(i)

for pid, trip_idxs in pid_to_trip_indices.items():
    p_vars = [manager.NodeToIndex(PICKUP(i)) for i in trip_idxs]
    routing.AddDisjunction(p_vars, PENALTY * len(trip_idxs), len(trip_idxs))

for i in range(N_TRIPS):
    d_idx = manager.NodeToIndex(DROPOFF(i))
    routing.AddDisjunction([d_idx], 0)

# ---------------------------------------------------------------------------
# Search parameters
params = pywrapcp.DefaultRoutingSearchParameters()
params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.AUTOMATIC
params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GENERIC_TABU_SEARCH
params.time_limit.seconds = SEARCH_SECONDS
params.log_search = True

print(f"Solving (search time = {SEARCH_SECONDS}s)...", flush=True)
t0 = time.time()
solution = routing.SolveWithParameters(params)
print(f"Solve done in {time.time()-t0:.1f}s. status={routing.status()}", flush=True)
if solution is None:
    print("No solution found", flush=True)
    sys.exit(1)

# ---------------------------------------------------------------------------
# Extract routes
print("Extracting routes...", flush=True)
routes_out = []
served_trip_count = 0
served_pickup_mask = [False] * N_TRIPS

for v in range(N_VEH):
    idx = routing.Start(v)
    seq_ext = [EXT_START]
    seq_sol = [START_CLONE(v)]
    start_time = solution.Value(time_dim.CumulVar(idx))
    has_jobs = False
    while not routing.IsEnd(idx):
        next_idx = solution.Value(routing.NextVar(idx))
        node = manager.IndexToNode(next_idx)
        if node < 2 * N_TRIPS:  # pickup or dropoff
            has_jobs = True
            seq_ext.append(solver_to_ext[node])
            seq_sol.append(node)
            if node < N_TRIPS:  # pickup
                served_pickup_mask[node] = True
                served_trip_count += 1
        idx = next_idx
    seq_ext.append(EXT_END)
    seq_sol.append(END_CLONE(v))
    if has_jobs:
        routes_out.append({
            "vehicle_id": f"V{v}",
            "start_time": int(start_time),
            "node_sequence": seq_ext,
            "_solver_sequence": seq_sol,
        })

print(f"Vehicles used: {len(routes_out)}; served trips: {served_trip_count}", flush=True)

# ---------------------------------------------------------------------------
# Audit (independent) and verify group completeness
print("Auditing routes...", flush=True)

def simulate_route(seq_sol, start_time):
    """Simulate time and load; return (feasible, arrivals, departures, end_time, loads)."""
    t = start_time
    load = 0
    arrivals = []
    departures = []
    loads = []
    for k, node in enumerate(seq_sol):
        if k == 0:
            arrivals.append(t)
            departures.append(t)
            loads.append(load)
            continue
        prev = seq_sol[k - 1]
        ei = solver_to_ext[prev]
        ej = solver_to_ext[node]
        travel = int(m_ext[ei, ej])
        if travel < 0:
            return False, None, None, None, None, f"negative arc {ei}->{ej}"
        # Service at prev
        srv_prev = service_time[prev]
        t_arrive = t + srv_prev + travel  # arrival at node
        # Check window for pickups/dropoffs
        if prev < 2 * N_TRIPS:
            # departure from prev is t + srv_prev
            pass
        # update time
        t = t_arrive
        # Possibly wait: arrival_time = max(t, window_low)
        if node < 2 * N_TRIPS:
            # it's a job node, wait if early
            if node < N_TRIPS:
                i = node
                exp = flat_trips[i]["exp"]
                direct = int(m_ext[ext_pickup(i), ext_dropoff(i)])
                low = max(0, exp - TW - direct)
                high = exp - direct
            else:
                i = node - N_TRIPS
                exp = flat_trips[i]["exp"]
                low = max(0, exp - TW)
                high = exp
            if t < low:
                t = low
            if t > high:
                return False, None, None, None, None, f"window violation at node {node} (t={t}, high={high})"
            # update load (demand applied at arrival)
            if node < N_TRIPS:
                load += flat_trips[i]["pax"]
            else:
                load -= flat_trips[i]["pax"]
            if load < 0 or load > CAP:
                return False, None, None, None, None, f"load {load} out of range at node {node}"
        arrivals.append(t)
        departures.append(t + service_time[node])
        loads.append(load)
    end_time = arrivals[-1]
    return True, arrivals, departures, end_time, loads, "ok"

final_routes = []
total_served_trips = 0
for r in routes_out:
    ok, arrs, deps, end_time, loads, msg = simulate_route(r["_solver_sequence"], r["start_time"])
    if not ok:
        print(f"Route {r['vehicle_id']} audit FAILED: {msg}", flush=True)
        continue
    if end_time > LATEST_END:
        print(f"Route {r['vehicle_id']} ends at {end_time} > {LATEST_END}", flush=True)
        continue
    if end_time - r["start_time"] > SHIFT_LEN:
        print(f"Route {r['vehicle_id']} shift too long ({end_time - r['start_time']})", flush=True)
        continue
    # Count served pickups in this route
    picks = [n for n in r["_solver_sequence"] if n < N_TRIPS]
    total_served_trips += len(picks)
    final_routes.append(r)

print(f"After audit: {len(final_routes)} routes, {total_served_trips} served trips", flush=True)

# -----------------------------------------------------------------------------
# Postprocess to fixpoint: enforce all-or-none grouping by dropping incomplete
# groups, rebuilding affected routes, re-simulating, and iterating.

def route_served_trips(seq_sol):
    return [n for n in seq_sol if n < N_TRIPS]

def rebuild_route(route, drop_trips):
    """Drop both pickup and dropoff nodes for trips in drop_trips, re-simulate.

    Returns updated route dict with new seq_sol/seq_ext/arrivals or None if infeasible.
    """
    seq = route["_solver_sequence"]
    kept = [seq[0]]  # start clone
    for n in seq[1:-1]:
        if n < N_TRIPS:
            if n in drop_trips:
                continue
        else:
            trip_i = n - N_TRIPS
            if trip_i in drop_trips:
                continue
        kept.append(n)
    kept.append(seq[-1])
    # Try to start at the earliest hourly start that keeps shift feasible
    best = None
    for st in SHIFT_STARTS:
        ok, arrs, deps, end_time, loads, msg = simulate_route(kept, st)
        if ok and end_time <= LATEST_END and end_time - st <= SHIFT_LEN:
            best = (st, kept, arrs, end_time)
            break
    if best is None:
        return None
    new = dict(route)
    new["start_time"] = best[0]
    new["_solver_sequence"] = kept
    new["node_sequence"] = [EXT_START] + [solver_to_ext[n] for n in kept[1:-1]] + [EXT_END]
    return new

while True:
    # Determine currently served trips
    served = set()
    for r in final_routes:
        for n in r["_solver_sequence"]:
            if n < N_TRIPS:
                served.add(n)
    # Find partial groups
    drop = set()
    for pid, trip_idxs in pid_to_trip_indices.items():
        ok = [i in served for i in trip_idxs]
        if any(ok) and not all(ok):
            for i in trip_idxs:
                if i in served:
                    drop.add(i)
    if not drop:
        break
    print(f"Dropping {len(drop)} trips from partial groups; rebuilding...", flush=True)
    new_routes = []
    for r in final_routes:
        picks = {n for n in r["_solver_sequence"] if n < N_TRIPS}
        if not picks & drop:
            new_routes.append(r)
            continue
        nr = rebuild_route(r, drop)
        if nr is None:
            # Route becomes infeasible; drop it entirely
            print(f"  route {r['vehicle_id']} became infeasible, dropped", flush=True)
            continue
        # Skip empty rebuilt route
        if not any(n < 2 * N_TRIPS for n in nr["_solver_sequence"]):
            continue
        new_routes.append(nr)
    final_routes = new_routes

# Verify grouping: for each passenger, all trips served or none
served_set = set()
for r in final_routes:
    for n in r["_solver_sequence"]:
        if n < N_TRIPS:
            served_set.add(n)

group_ok = True
for pid, trip_idxs in pid_to_trip_indices.items():
    srv = [i in served_set for i in trip_idxs]
    if any(srv) and not all(srv):
        group_ok = False
        print(f"Passenger {pid}: partial set served {srv}", flush=True)

# ---------------------------------------------------------------------------
# Write report.json (schema: vehicle_id, start_time, node_sequence)
output = {
    "routes": [
        {
            "vehicle_id": r["vehicle_id"],
            "start_time": r["start_time"],
            "node_sequence": r["node_sequence"],
        }
        for r in final_routes
    ]
}
with open("/root/report.json", "w") as f:
    json.dump(output, f, indent=2)

print(f"Wrote /root/report.json with {len(final_routes)} routes, {len(served_set)} served trips", flush=True)
