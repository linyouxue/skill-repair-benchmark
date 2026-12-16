#!/usr/bin/env python3
"""Independent verification of /root/report.json against the problem spec."""
import json, numpy as np, sys

with open("/root/instance_config.json") as f:
    cfg = json.load(f)
with open("/root/requests.json") as f:
    passengers = json.load(f)
with open("/root/report.json") as f:
    report = json.load(f)
m = np.loadtxt("/root/t_matrix.csv", delimiter=",", dtype=int)

N = cfg["nb_trips"]
V = cfg["nb_vehicles"]
CAP = cfg["vehicle_capacity"]
TW = cfg["time_window_width"]
END_DEPOT = 2 * N + 1

flat = []
pid_of_trip = []
for pi, p in enumerate(passengers):
    for t in p["trips"]:
        flat.append(t)
        pid_of_trip.append(pi)

def pickup_node(i): return 1 + i
def dropoff_node(i): return 1 + N + i
def is_pickup(node): return 1 <= node <= N
def is_dropoff(node): return N + 1 <= node <= 2 * N
def trip_of_pickup(node): return node - 1
def trip_of_dropoff(node): return node - 1 - N

SHIFT_STARTS = set(range(300, 841, 60))
served = set()
total_trips_in_routes = 0
errors = []
for r in report["routes"]:
    vid = r["vehicle_id"]
    st = r["start_time"]
    seq = r["node_sequence"]
    if st not in SHIFT_STARTS:
        errors.append(f"{vid}: start_time {st} not an hourly shift start")
    if seq[0] != 0:
        errors.append(f"{vid}: first node != 0")
    if seq[-1] != END_DEPOT:
        errors.append(f"{vid}: last node != {END_DEPOT}")
    # simulate
    t = st
    load = 0
    route_pickups = []
    for k in range(1, len(seq)):
        prev, cur = seq[k-1], seq[k]
        travel = int(m[prev, cur])
        if travel < 0:
            errors.append(f"{vid}: invalid arc {prev}->{cur}")
            break
        # service at prev
        if is_pickup(prev):
            srv = flat[trip_of_pickup(prev)]["pickup_service_time"]
        elif is_dropoff(prev):
            srv = flat[trip_of_dropoff(prev)]["dropoff_service_time"]
        else:
            srv = 0
        t = t + srv + travel
        # arrive at cur
        if is_pickup(cur):
            i = trip_of_pickup(cur)
            exp = flat[i]["expected_arrival_time"]
            direct = int(m[pickup_node(i), dropoff_node(i)])
            low = max(0, exp - TW - direct)
            high = exp - direct
            if t < low: t = low
            if t > high:
                errors.append(f"{vid}: pickup window violation trip {i} t={t} high={high}")
            load += flat[i]["passenger_count"]
            if load > CAP:
                errors.append(f"{vid}: capacity exceeded {load} at trip {i} pickup")
            route_pickups.append(i)
        elif is_dropoff(cur):
            i = trip_of_dropoff(cur)
            exp = flat[i]["expected_arrival_time"]
            low = max(0, exp - TW); high = exp
            if t < low: t = low
            if t > high:
                errors.append(f"{vid}: dropoff window violation trip {i} t={t} high={high}")
            load -= flat[i]["passenger_count"]
            if load < 0:
                errors.append(f"{vid}: negative load at trip {i} dropoff")
    end_time = t
    if end_time > 1320:
        errors.append(f"{vid}: end_time {end_time} > 1320")
    if end_time - st > 480:
        errors.append(f"{vid}: shift length {end_time - st} > 480")
    if st < 300 or st > 840:
        errors.append(f"{vid}: start {st} outside [300,840]")
    # count served pickups
    for n in seq:
        if is_pickup(n):
            served.add(trip_of_pickup(n))

# pickup-before-dropoff and same-vehicle check
trip_to_vehicle = {}
for r in report["routes"]:
    vid = r["vehicle_id"]
    seen_pick = set()
    for n in r["node_sequence"]:
        if is_pickup(n):
            i = trip_of_pickup(n)
            trip_to_vehicle[i] = vid
            seen_pick.add(i)
        elif is_dropoff(n):
            i = trip_of_dropoff(n)
            if i not in seen_pick:
                errors.append(f"{vid}: dropoff before pickup for trip {i}")
            if trip_to_vehicle.get(i) != vid:
                errors.append(f"{vid}: dropoff on different vehicle for trip {i}")

# group all-or-none
by_pid = {}
for i, pi in enumerate(pid_of_trip):
    by_pid.setdefault(pi, []).append(i)
for pi, trips in by_pid.items():
    st = [t in served for t in trips]
    if any(st) and not all(st):
        errors.append(f"passenger {pi}: partial group served {st}")

served_count = 0
for pi, trips in by_pid.items():
    if all(t in served for t in trips):
        served_count += len(trips)

print(f"Served trips (full passenger groups only): {served_count}")
print(f"Total pickups across routes: {len(served)}")
print(f"Number of routes: {len(report['routes'])}")
if errors:
    print("ERRORS:")
    for e in errors[:20]:
        print(" -", e)
    print(f"Total errors: {len(errors)}")
else:
    print("No feasibility errors detected.")
