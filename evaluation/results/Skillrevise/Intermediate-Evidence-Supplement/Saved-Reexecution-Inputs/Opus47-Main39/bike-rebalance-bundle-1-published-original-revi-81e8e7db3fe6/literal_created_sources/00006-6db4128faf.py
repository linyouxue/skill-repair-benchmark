import json, math
from pathlib import Path

EARTH_R = 3960.0
DATA = json.loads(Path("/root/data.json").read_text())
REPORT = json.loads(Path("/root/report.json").read_text())
depot = DATA["depot"]
cap = DATA["vehicle_capacity"]
pw = DATA["penalty_weight"]
stations_data = DATA["stations"]
id_to_idx = {int(s["id"]): i for i, s in enumerate(stations_data)}


def gc(a, b, r=EARTH_R):
    lat1=float(a["latitude"]);lon1=float(a["longitude"])
    lat2=float(b["latitude"]);lon2=float(b["longitude"])
    d2r=math.pi/180
    p1=(90-lat1)*d2r;p2=(90-lat2)*d2r;t1=lon1*d2r;t2=lon2*d2r
    c=math.sin(p1)*math.sin(p2)*math.cos(t1-t2)+math.cos(p1)*math.cos(p2)
    c=max(-1,min(1,c))
    return math.acos(c)*r


def loc(node):
    if node in ("depot_start","depot_end"):
        return depot
    return stations_data[id_to_idx[int(node)]]


errors = []
station_pu = {int(s["id"]):0 for s in stations_data}
station_do = {int(s["id"]):0 for s in stations_data}
total_travel = 0.0

for v in REPORT["vehicles"]:
    route = v["route"]
    if route[0] != "depot_start" or route[-1] != "depot_end":
        errors.append(f"vehicle {v['vehicle_id']} bad route endpoints")
    non_depot = route[1:-1]
    if len(non_depot) == 0:
        errors.append(f"vehicle {v['vehicle_id']} did not visit any station")
    if len(set(non_depot)) != len(non_depot):
        errors.append(f"vehicle {v['vehicle_id']} repeats a station")
    # travel
    for a,b in zip(route[:-1], route[1:]):
        total_travel += gc(loc(a), loc(b))
    # load
    load = v["start_load"]
    if load != 0:
        errors.append(f"vehicle {v['vehicle_id']} start_load != 0")
    stops = v["stops"]
    if len(stops) != len(non_depot):
        errors.append(f"vehicle {v['vehicle_id']} stops length mismatch")
    for stop, sid in zip(stops, non_depot):
        if stop["station_id"] != sid:
            errors.append(f"stop station mismatch vehicle {v['vehicle_id']}")
        p = stop["bikes_picked_up"]; d = stop["bikes_dropped_off"]
        if p>0 and d>0:
            errors.append(f"vehicle {v['vehicle_id']} both pu/do at {sid}")
        load = load + p - d
        if abs(load - stop["load_after_stop"]) > 1e-6:
            errors.append(f"vehicle {v['vehicle_id']} load mismatch at {sid}: {load} vs {stop['load_after_stop']}")
        if load < -1e-6 or load > cap + 1e-6:
            errors.append(f"vehicle {v['vehicle_id']} load out of range at {sid}: {load}")
        station_pu[sid] += p
        station_do[sid] += d
    if abs(load - v["end_load"]) > 1e-6:
        errors.append(f"vehicle {v['vehicle_id']} end_load mismatch")

# Station-level
total_unmet = 0.0
for sinfo in REPORT["stations"]:
    sid = sinfo["station_id"]
    idx = id_to_idx[sid]
    tgt = stations_data[idx]["net_rebalancing_target"]
    init = stations_data[idx]["initial_bikes"]
    scap = stations_data[idx]["station_capacity"]
    tp = station_pu[sid]
    td = station_do[sid]
    if sinfo["total_bikes_picked_up"] != tp:
        errors.append(f"station {sid} tp mismatch {sinfo['total_bikes_picked_up']} vs {tp}")
    if sinfo["total_bikes_dropped_off"] != td:
        errors.append(f"station {sid} td mismatch")
    nc = tp - td
    if sinfo["net_bike_change"] != nc:
        errors.append(f"station {sid} net mismatch")
    um = abs(tgt - nc)
    if sinfo["unmet_rebalancing_amount"] != um:
        errors.append(f"station {sid} unmet mismatch")
    final = init - tp + td
    if final < 0 or final > scap:
        errors.append(f"station {sid} inventory out of range: {final}")
    total_unmet += um

# Summary
s = REPORT["summary"]
if abs(s["travel_distance_miles"] - total_travel) > 1e-6:
    errors.append(f"travel mismatch {s['travel_distance_miles']} vs {total_travel}")
if abs(s["total_unmet_rebalancing_amount"] - total_unmet) > 1e-6:
    errors.append(f"unmet mismatch")
pen = pw * total_unmet
if abs(s["unmet_rebalancing_penalty"] - pen) > 1e-6:
    errors.append(f"penalty mismatch")
if abs(s["objective"] - (total_travel + pen)) > 1e-6:
    errors.append(f"objective mismatch")

print("errors:", errors if errors else "none")
print(f"travel={total_travel:.6f} unmet={total_unmet} penalty={pen} obj={total_travel+pen:.6f}")

# Greedy baseline for travel sanity: all stations in one route (nearest neighbor)
def greedy():
    unvisited = set(id_to_idx.keys())
    cur = "depot_start"
    route = [cur]
    while unvisited:
        best = min(unvisited, key=lambda s: gc(loc(route[-1] if route[-1] != 'depot_start' else 'depot_start'), loc(s)))
        route.append(best)
        unvisited.remove(best)
    route.append("depot_end")
    tot = sum(gc(loc(a), loc(b)) for a,b in zip(route[:-1], route[1:]))
    return tot
print("greedy single-route travel:", greedy())
