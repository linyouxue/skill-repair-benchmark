import json
import math
from pathlib import Path
from pyscipopt import Model, quicksum

DATA = json.loads(Path("/root/data.json").read_text())

EARTH_R = 3960.0
vehicle_count = DATA["vehicle_count"]
cap = DATA["vehicle_capacity"]
penalty_weight = DATA["penalty_weight"]
depot = DATA["depot"]
stations_data = DATA["stations"]

station_ids = [int(s["id"]) for s in stations_data]
n = len(station_ids)
id_to_idx = {sid: i for i, sid in enumerate(station_ids)}
target = [int(s["net_rebalancing_target"]) for s in stations_data]
initial = [int(s["initial_bikes"]) for s in stations_data]
scap = [int(s["station_capacity"]) for s in stations_data]


def great_circle_miles(a, b, radius=EARTH_R):
    lat1 = float(a["latitude"]); lon1 = float(a["longitude"])
    lat2 = float(b["latitude"]); lon2 = float(b["longitude"])
    d2r = math.pi / 180.0
    phi1 = (90.0 - lat1) * d2r; phi2 = (90.0 - lat2) * d2r
    th1 = lon1 * d2r; th2 = lon2 * d2r
    c = math.sin(phi1)*math.sin(phi2)*math.cos(th1-th2) + math.cos(phi1)*math.cos(phi2)
    c = max(-1.0, min(1.0, c))
    return math.acos(c) * radius


def node_loc(node):
    if node == "S" or node == "E":
        return depot
    return stations_data[node]


START = "S"
END = "E"
stations_idx = list(range(n))
from_nodes = [START] + stations_idx
to_nodes = stations_idx + [END]

arcs = []
for i in from_nodes:
    for j in to_nodes:
        if i == j:
            continue
        if i == START and j == END:
            continue  # vehicle must visit at least one station
        arcs.append((i, j))

dist = {(i, j): great_circle_miles(node_loc(i), node_loc(j)) for (i, j) in arcs}

model = Model("rebalance")
model.hideOutput()

V = range(vehicle_count)

x = {(v, i, j): model.addVar(vtype="B", name=f"x_{v}_{i}_{j}") for v in V for (i, j) in arcs}
pu = {(v, i): model.addVar(vtype="I", lb=0, ub=cap, name=f"pu_{v}_{i}") for v in V for i in stations_idx}
do = {(v, i): model.addVar(vtype="I", lb=0, ub=cap, name=f"do_{v}_{i}") for v in V for i in stations_idx}
psel = {(v, i): model.addVar(vtype="B", name=f"psel_{v}_{i}") for v in V for i in stations_idx}
dsel = {(v, i): model.addVar(vtype="B", name=f"dsel_{v}_{i}") for v in V for i in stations_idx}
load = {(v, i): model.addVar(vtype="C", lb=0, ub=cap, name=f"load_{v}_{i}") for v in V for i in stations_idx}
order = {(v, i): model.addVar(vtype="C", lb=1, ub=n, name=f"ord_{v}_{i}") for v in V for i in stations_idx}

# Visit indicator (sum of outgoing arcs from station i for vehicle v)
def visit_expr(v, i):
    return quicksum(x[v, i, j] for j in to_nodes if (i, j) in arcs)

# Depot: exactly one out of START and one into END (vehicle must visit at least one station)
for v in V:
    model.addCons(quicksum(x[v, START, j] for j in stations_idx) == 1)
    model.addCons(quicksum(x[v, i, END] for i in stations_idx) == 1)
    for i in stations_idx:
        incoming = quicksum(x[v, j, i] for j in from_nodes if (j, i) in arcs)
        outgoing = quicksum(x[v, i, j] for j in to_nodes if (i, j) in arcs)
        model.addCons(incoming == outgoing)
        model.addCons(outgoing <= 1)

# pickup/dropoff only when visited; mutually exclusive per stop
for v in V:
    for i in stations_idx:
        vi = visit_expr(v, i)
        model.addCons(psel[v, i] + dsel[v, i] <= vi)
        model.addCons(pu[v, i] <= cap * psel[v, i])
        model.addCons(do[v, i] <= cap * dsel[v, i])

# Load propagation. Define load[v,i] as load after serving station i.
# For arc (i,j) with i,j both stations: load[v,j] = load[v,i] + pu[v,j] - do[v,j]
# For arc (START, j): load[v,j] = pu[v,j] - do[v,j]  (start_load=0)
BIG = cap + 1
for v in V:
    for i in stations_idx:
        for j in stations_idx:
            if i == j:
                continue
            # load[v,j] - load[v,i] - pu[v,j] + do[v,j] <= M*(1 - x)
            model.addCons(load[v, j] - load[v, i] - pu[v, j] + do[v, j] <= BIG * (1 - x[v, i, j]))
            model.addCons(load[v, i] + pu[v, j] - do[v, j] - load[v, j] <= BIG * (1 - x[v, i, j]))
    for j in stations_idx:
        # arc START -> j
        model.addCons(load[v, j] - pu[v, j] + do[v, j] <= BIG * (1 - x[v, START, j]))
        model.addCons(pu[v, j] - do[v, j] - load[v, j] <= BIG * (1 - x[v, START, j]))

# MTZ subtour elimination
for v in V:
    for i in stations_idx:
        for j in stations_idx:
            if i != j:
                model.addCons(order[v, i] - order[v, j] + n * x[v, i, j] <= n - 1)

# Station-level inventory feasibility
total_pu = {}
total_do = {}
for i in stations_idx:
    total_pu[i] = quicksum(pu[v, i] for v in V)
    total_do[i] = quicksum(do[v, i] for v in V)
    # final inventory bounds
    model.addCons(initial[i] - total_pu[i] + total_do[i] >= 0)
    model.addCons(initial[i] - total_pu[i] + total_do[i] <= scap[i])

# Unmet rebalancing (absolute deviation)
unmet = {i: model.addVar(vtype="C", lb=0, name=f"unmet_{i}") for i in stations_idx}
for i in stations_idx:
    net_i = total_pu[i] - total_do[i]
    model.addCons(net_i - target[i] <= unmet[i])
    model.addCons(target[i] - net_i <= unmet[i])

# Objective
travel = quicksum(dist[i, j] * x[v, i, j] for v in V for (i, j) in arcs)
penalty = penalty_weight * quicksum(unmet[i] for i in stations_idx)
model.setObjective(travel + penalty, "minimize")

model.setParam("limits/time", 180.0)
model.setParam("limits/gap", 0.0)
model.optimize()

if model.getNSols() == 0:
    raise RuntimeError(f"No solution; status={model.getStatus()}")

print("status:", model.getStatus(), "obj:", model.getObjVal())

# Extract routes
def val(var):
    return model.getVal(var)

def extract_route(v):
    # follow arcs from START
    succ = {}
    for (i, j) in arcs:
        if val(x[v, i, j]) > 0.5:
            succ[i] = j
    route = [START]
    cur = START
    while cur != END:
        if cur not in succ:
            raise RuntimeError(f"disconnected vehicle {v} at {cur}")
        nxt = succ[cur]
        route.append(nxt)
        cur = nxt
    return route

vehicles_report = []
for v in V:
    route_internal = extract_route(v)
    stops = []
    cur_load = 0.0
    for node in route_internal[1:-1]:
        p = round(val(pu[v, node]))
        d = round(val(do[v, node]))
        cur_load = cur_load + p - d
        stops.append({
            "station_id": station_ids[node],
            "bikes_picked_up": float(p),
            "bikes_dropped_off": float(d),
            "load_after_stop": float(cur_load),
        })
    route_report = [START if n_ == START else END if n_ == END else station_ids[n_] for n_ in route_internal]
    route_report = ["depot_start" if r == START else "depot_end" if r == END else r for r in route_report]
    vehicles_report.append({
        "vehicle_id": v + 1,
        "start_load": 0.0,
        "route": route_report,
        "stops": stops,
        "end_load": float(cur_load),
    })

# Station report
stations_report = []
total_unmet = 0.0
for i in stations_idx:
    tp = sum(round(val(pu[v, i])) for v in V)
    td = sum(round(val(do[v, i])) for v in V)
    nc = tp - td
    um = abs(target[i] - nc)
    total_unmet += um
    stations_report.append({
        "station_id": station_ids[i],
        "net_rebalancing_target": float(target[i]),
        "total_bikes_picked_up": float(tp),
        "total_bikes_dropped_off": float(td),
        "net_bike_change": float(nc),
        "unmet_rebalancing_amount": float(um),
    })

# Travel distance recomputed from routes
def route_distance(route):
    tot = 0.0
    for a, b in zip(route[:-1], route[1:]):
        la = depot if a in ("depot_start", "depot_end") else stations_data[id_to_idx[int(a)]]
        lb = depot if b in ("depot_start", "depot_end") else stations_data[id_to_idx[int(b)]]
        tot += great_circle_miles(la, lb)
    return tot

travel_dist = sum(route_distance(v["route"]) for v in vehicles_report)
unmet_penalty = penalty_weight * total_unmet
objective = travel_dist + unmet_penalty

report = {
    "summary": {
        "objective": objective,
        "travel_distance_miles": travel_dist,
        "unmet_rebalancing_penalty": unmet_penalty,
        "total_unmet_rebalancing_amount": float(total_unmet),
    },
    "vehicles": vehicles_report,
    "stations": stations_report,
}

Path("/root/report.json").write_text(json.dumps(report, indent=2))
print("solver objective:", model.getObjVal())
print("reconstructed objective:", objective)
print("travel:", travel_dist, "unmet:", total_unmet, "penalty:", unmet_penalty)
