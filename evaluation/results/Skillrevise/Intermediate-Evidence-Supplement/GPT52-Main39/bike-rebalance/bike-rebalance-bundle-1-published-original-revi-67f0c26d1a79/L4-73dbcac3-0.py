import json, math
from pathlib import Path
from pyscipopt import Model, quicksum

DATA_PATH = Path('/root/data.json')
REPORT_PATH = Path('/root/report.json')

data = json.loads(DATA_PATH.read_text())
K = int(data['vehicle_count'])
CAP = int(data['vehicle_capacity'])
penalty_weight = float(data['penalty_weight'])

dept = data['depot']
stations_data = data['stations']

# Build id/index mappings
station_ids = [int(s['id']) for s in stations_data]
if len(station_ids) != len(set(station_ids)):
    raise ValueError('duplicate station ids')
id_to_idx = {sid: i for i, sid in enumerate(station_ids)}
idx_to_id = {i: sid for sid, i in id_to_idx.items()}

n = len(station_ids)
STATIONS = list(range(n))
START = n
END = n + 1

# Great-circle distance miles with Earth radius 3960.0

def great_circle_miles(a, b, radius=3960.0):
    lat1 = float(a['latitude']); lon1 = float(a['longitude'])
    lat2 = float(b['latitude']); lon2 = float(b['longitude'])
    deg_to_rad = math.pi / 180.0
    phi1 = (90.0 - lat1) * deg_to_rad
    phi2 = (90.0 - lat2) * deg_to_rad
    theta1 = lon1 * deg_to_rad
    theta2 = lon2 * deg_to_rad
    cos_arc = (
        math.sin(phi1) * math.sin(phi2) * math.cos(theta1 - theta2)
        + math.cos(phi1) * math.cos(phi2)
    )
    cos_arc = max(-1.0, min(1.0, cos_arc))
    return math.acos(cos_arc) * radius

loc_station = [
    {'latitude': float(s['latitude']), 'longitude': float(s['longitude'])}
    for s in stations_data
]
loc_depot = {'latitude': float(dept['latitude']), 'longitude': float(dept['longitude'])}

def node_loc(node):
    if node in (START, END):
        return loc_depot
    return loc_station[int(node)]

from_nodes = [START] + STATIONS
to_nodes = STATIONS + [END]

arcs = [(i, j) for i in from_nodes for j in to_nodes if i != j and not (i == START and j == END)]

dist = {(i, j): great_circle_miles(node_loc(i), node_loc(j)) for (i, j) in arcs}

# Model
m = Model('bike_rebalancing')
m.hideOutput(True)

x = {(v, i, j): m.addVar(vtype='B', name=f"x_{v}_{i}_{j}") for v in range(K) for (i, j) in arcs}

# visit indicator (binary)
visit = {(v, i): m.addVar(vtype='B', name=f"visit_{v}_{i}") for v in range(K) for i in STATIONS}
for v in range(K):
    for i in STATIONS:
        m.addCons(visit[v, i] == quicksum(x[v, i, j] for j in to_nodes if j != i))

# Service decisions
pick = {(v, i): m.addVar(vtype='I', lb=0, ub=CAP, name=f"pick_{v}_{i}") for v in range(K) for i in STATIONS}
drop = {(v, i): m.addVar(vtype='I', lb=0, ub=CAP, name=f"drop_{v}_{i}") for v in range(K) for i in STATIONS}
dir_pick = {(v, i): m.addVar(vtype='B', name=f"dirpick_{v}_{i}") for v in range(K) for i in STATIONS}

for v in range(K):
    for i in STATIONS:
        m.addCons(dir_pick[v, i] <= visit[v, i])
        m.addCons(pick[v, i] <= CAP * dir_pick[v, i])
        m.addCons(drop[v, i] <= CAP * (1 - dir_pick[v, i]))
        m.addCons(drop[v, i] <= CAP * visit[v, i])

# Vehicle route constraints
for v in range(K):
    m.addCons(quicksum(x[v, START, j] for j in STATIONS) == 1)  # must go to a station
    m.addCons(quicksum(x[v, i, END] for i in STATIONS) == 1)    # must return from a station

    for i in STATIONS:
        incoming = quicksum(x[v, h, i] for h in from_nodes if h != i)
        outgoing = quicksum(x[v, i, j] for j in to_nodes if j != i)
        m.addCons(incoming == outgoing)
        m.addCons(outgoing <= 1)

# Subtour elimination via single-commodity flow
flow_arcs = [(i, j) for i in ([START] + STATIONS) for j in STATIONS if i != j]
f = {(v, i, j): m.addVar(vtype='C', lb=0, ub=n, name=f"f_{v}_{i}_{j}") for v in range(K) for (i, j) in flow_arcs}

for v in range(K):
    total_visits = quicksum(visit[v, i] for i in STATIONS)
    m.addCons(quicksum(f[v, START, j] for j in STATIONS) == total_visits)

    for (i, j) in flow_arcs:
        if (i, j) in dist:  # x exists only on valid arcs
            m.addCons(f[v, i, j] <= n * x[v, i, j])
        else:
            # should not happen
            m.addCons(f[v, i, j] == 0)

    for i in STATIONS:
        incoming_flow = quicksum(f[v, h, i] for h in ([START] + STATIONS) if h != i)
        outgoing_flow = quicksum(f[v, i, j] for j in STATIONS if j != i)
        m.addCons(incoming_flow - outgoing_flow == visit[v, i])

# Load propagation
start_load = {v: m.addVar(vtype='I', lb=0, ub=CAP, name=f"startload_{v}") for v in range(K)}
end_load = {v: m.addVar(vtype='I', lb=0, ub=CAP, name=f"endload_{v}") for v in range(K)}
load_after = {(v, i): m.addVar(vtype='I', lb=0, ub=CAP, name=f"load_{v}_{i}") for v in range(K) for i in STATIONS}

M = 2 * CAP
for v in range(K):
    for j in STATIONS:
        if (START, j) in dist:
            expr = load_after[v, j] - start_load[v] - pick[v, j] + drop[v, j]
            m.addCons(expr <= M * (1 - x[v, START, j]))
            m.addCons(expr >= -M * (1 - x[v, START, j]))

    for i in STATIONS:
        for j in STATIONS:
            if i == j:
                continue
            if (i, j) not in dist:
                continue
            expr = load_after[v, j] - load_after[v, i] - pick[v, j] + drop[v, j]
            m.addCons(expr <= M * (1 - x[v, i, j]))
            m.addCons(expr >= -M * (1 - x[v, i, j]))

    for i in STATIONS:
        if (i, END) not in dist:
            continue
        expr = end_load[v] - load_after[v, i]
        m.addCons(expr <= M * (1 - x[v, i, END]))
        m.addCons(expr >= -M * (1 - x[v, i, END]))

# Station inventory constraints and unmet penalty
initial = [int(s['initial_bikes']) for s in stations_data]
cap_station = [int(s['station_capacity']) for s in stations_data]
target = [int(s['net_rebalancing_target']) for s in stations_data]

total_pick = {i: quicksum(pick[v, i] for v in range(K)) for i in STATIONS}
total_drop = {i: quicksum(drop[v, i] for v in range(K)) for i in STATIONS}

unmet = {i: m.addVar(vtype='I', lb=0, name=f"unmet_{i}") for i in STATIONS}

for i in STATIONS:
    final_inv = initial[i] - total_pick[i] + total_drop[i]
    m.addCons(final_inv >= 0)
    m.addCons(final_inv <= cap_station[i])

    net_change = total_pick[i] - total_drop[i]
    m.addCons(target[i] - net_change <= unmet[i])
    m.addCons(net_change - target[i] <= unmet[i])

# Objective
travel = quicksum(dist[i, j] * x[v, i, j] for v in range(K) for (i, j) in arcs)
pen = penalty_weight * quicksum(unmet[i] for i in STATIONS)
m.setObjective(travel + pen, 'minimize')

m.setParam('limits/time', 20.0)
m.optimize()

if m.getNSols() == 0:
    raise RuntimeError(f"No feasible solution found, status={m.getStatus()}")

# Extract routes

def get_x(v, i, j):
    return m.getVal(x[v, i, j])

def extract_route(v):
    succ = {}
    for (i, j) in arcs:
        if get_x(v, i, j) > 0.5:
            succ[i] = j
    if START not in succ:
        raise RuntimeError('route missing START outgoing')
    route = [START]
    cur = START
    seen = {START}
    while cur != END:
        cur = succ.get(cur)
        if cur is None:
            raise RuntimeError('route disconnected')
        if cur in seen and cur != END:
            raise RuntimeError('cycle detected')
        route.append(cur)
        seen.add(cur)
    return route

routes = [extract_route(v) for v in range(K)]

# Build report vehicles
report_vehicles = []

# Precompute station totals for report
station_tot_pick = [0]*n
station_tot_drop = [0]*n
for i in STATIONS:
    station_tot_pick[i] = int(round(sum(m.getVal(pick[v, i]) for v in range(K))))
    station_tot_drop[i] = int(round(sum(m.getVal(drop[v, i]) for v in range(K))))

for v in range(K):
    r = routes[v]
    route_ids = ['depot_start']
    stops = []
    for node in r[1:-1]:
        sid = idx_to_id[int(node)]
        route_ids.append(sid)
        p = int(round(m.getVal(pick[v, node])))
        d = int(round(m.getVal(drop[v, node])))
        la = int(round(m.getVal(load_after[v, node])))
        stops.append({
            'station_id': sid,
            'bikes_picked_up': float(p),
            'bikes_dropped_off': float(d),
            'load_after_stop': float(la),
        })
    route_ids.append('depot_end')

    report_vehicles.append({
        'vehicle_id': v + 1,
        'start_load': float(int(round(m.getVal(start_load[v])))),
        'route': route_ids,
        'stops': stops,
        'end_load': float(int(round(m.getVal(end_load[v])))),
    })

# Stations section
report_stations = []
for i, sid in enumerate(station_ids):
    net_change = station_tot_pick[i] - station_tot_drop[i]
    unmet_amt = abs(target[i] - net_change)
    report_stations.append({
        'station_id': sid,
        'net_rebalancing_target': float(target[i]),
        'total_bikes_picked_up': float(station_tot_pick[i]),
        'total_bikes_dropped_off': float(station_tot_drop[i]),
        'net_bike_change': float(net_change),
        'unmet_rebalancing_amount': float(unmet_amt),
    })

# Compute travel distance from selected arcs (robust)
travel_distance = 0.0
for v in range(K):
    for (i, j) in arcs:
        if get_x(v, i, j) > 0.5:
            travel_distance += dist[i, j]

# Penalty from station unmet amounts
total_unmet = sum(abs(target[i] - (station_tot_pick[i] - station_tot_drop[i])) for i in STATIONS)
unmet_penalty = penalty_weight * float(total_unmet)
objective = travel_distance + unmet_penalty

report = {
    'summary': {
        'objective': float(objective),
        'travel_distance_miles': float(travel_distance),
        'unmet_rebalancing_penalty': float(unmet_penalty),
        'total_unmet_rebalancing_amount': float(total_unmet),
    },
    'vehicles': report_vehicles,
    'stations': report_stations,
}

REPORT_PATH.write_text(json.dumps(report, indent=2, sort_keys=False) + '\n')
print('WROTE', REPORT_PATH)
print('objective', objective)
print('travel', travel_distance)
print('unmet', total_unmet, 'penalty', unmet_penalty)
