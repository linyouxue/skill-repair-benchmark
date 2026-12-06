"""Certify two-truck optima by attaining a routing lower bound with feasible loads."""
import csv
import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
from numba import njit

ROOT = Path(__file__).resolve().parents[1]
CASES_PER_GROUP = 10
GROUPS = [("group_00", "nyc", "morning"), ("group_01", "nyc", "midday"),
          ("group_02", "chicago", "morning"), ("group_03", "chicago", "midday")]
PENALTY = 0.5
INITIAL_BIKES = 10
STATION_CAPACITY = 20
MIN_ACTIVE_STATIONS = 7


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def distance(a, b):
    la, lb = map(math.radians, [a["latitude"], b["latitude"]])
    lon = math.radians(a["longitude"] - b["longitude"])
    hav = math.sin((la-lb)/2)**2 + math.cos(la)*math.cos(lb)*math.sin(lon/2)**2
    return 7920 * math.asin(math.sqrt(hav))


@njit
def tours(dist):
    n = len(dist) - 1
    size = 1 << n
    path = np.full((size, n), np.inf)
    parent = np.full((size, n), -1)
    cycle = np.full(size, np.inf)
    last = np.full(size, -1)
    for mask in range(1, size):
        for j in range(n):
            if not mask & (1 << j):
                continue
            rest = mask ^ (1 << j)
            if rest == 0:
                path[mask, j] = dist[n, j]
            else:
                for k in range(n):
                    cost = path[rest, k] + dist[k, j]
                    if cost < path[mask, j]:
                        path[mask, j], parent[mask, j] = cost, k
            length = path[mask, j] + dist[j, n]
            if length < cycle[mask]:
                cycle[mask], last[mask] = length, j
    two = np.full(size, np.inf)
    split = np.zeros(size, dtype=np.int64)
    for mask in range(1, size):
        part = (mask - 1) & mask
        if part == 0:
            two[mask], split[mask] = 2 * cycle[mask], mask
        while part:
            length = cycle[part] + cycle[mask ^ part]
            if length < two[mask]:
                two[mask], split[mask] = length, part
            part = (part - 1) & mask
    return parent, last, two, split


def route(mask, parent, last):
    j = int(last[mask])
    order = []
    while mask:
        order.append(j)
        j, mask = int(parent[mask, j]), mask ^ (1 << j)
    return order


def certify(data, geometry, visits):
    parent, last, travel, split = geometry
    stations = data["stations"]
    target = np.array([s["net_rebalancing_target"] for s in stations])
    best_at_station = np.array([max(s["initial_bikes"] - s["station_capacity"],
                                 min(s["initial_bikes"], int(t))) for s,t in zip(stations, target)])
    net = visits * best_at_station
    w = data["penalty_weight"]
    bound = travel + w * np.abs(target - net).sum(axis=1)
    mask = int(np.argmin(bound))
    best = net[mask]
    other = np.any(net != best, axis=1)
    gap = min(w, float(np.min(bound[other]) - bound[mask])) if other.any() else w
    if gap <= 0.00001:
        return None
    first = int(split[mask])
    second = mask ^ first
    orders = [route(first, parent, last), route(second or first, parent, last)]
    actions = []
    for index, order in enumerate(orders):
        deltas = [int(best[i]) if index == 0 or second else 0 for i in order]
        loads = np.cumsum([0, *deltas])
        if np.ptp(loads) > data["vehicle_capacity"]:
            return None
        actions.append({"start_load": int(-loads.min()), "stops": [
            [stations[i]["id"], change] for i, change in zip(order, deltas)]})
    return {"net": {str(s["id"]): int(v) for s,v in zip(stations,best)},
            "objective": float(bound[mask]), "other_net_gap_lower_bound": gap, "witness": actions}


def networks(source):
    base = json.loads((ROOT / "environment/data.json").read_text())
    chicago = json.loads((source / "divvy_stations.json").read_text(encoding="utf-8"))
    raw = {"nyc": (base["depot"], base["stations"]), "chicago": (chicago["depot"], chicago["stations"])}
    result = {}
    for region, (depot, stations) in raw.items():
        if len(stations) != 15 or any(s["station_capacity"] < STATION_CAPACITY for s in stations):
            raise ValueError(f"{region}: need 15 stations with at least {STATION_CAPACITY} docks")
        result[region] = dict(
            base, depot=depot, penalty_weight=PENALTY,
            stations=[{k: s[k] for k in ("id", "latitude", "longitude")} |
                      {"station_capacity": STATION_CAPACITY, "initial_bikes": INITIAL_BIKES}
                      for s in stations],
        )
    return result


def demand_data(path):
    flows = defaultdict(dict)
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            flows[row["date"], row["window"]][int(row["station_id"])] = int(row["arrivals"]) - int(row["departures"])
    return flows


def main(output, chicago_source):
    bases = networks(chicago_source)
    geometries = {}
    for region, base in bases.items():
        points = [*base["stations"], base["depot"]]
        geometries[region] = tours(np.array([[distance(a, b) for b in points] for a in points]))
    n = len(bases["nyc"]["stations"])
    visits = (np.arange(1 << n)[:, None] >> np.arange(n)) & 1
    flows = {"nyc": demand_data(ROOT / "source/trip_counts.csv"),
             "chicago": demand_data(chicago_source / "divvy_trip_counts.csv")}
    nyc_days = {day for day, _ in flows["nyc"]}
    chicago_days = {day for day, _ in flows["chicago"]}
    common_dates = nyc_days & chicago_days
    by_group = {g: {} for g,_,_ in GROUPS}
    dates = []
    frozen = {}
    scanned = 0
    for day in sorted(common_dates):
        scanned += 1
        cases = {}
        for group, region, window in GROUPS:
            base = bases[region]
            demand = flows[region].get((day, window), {})
            stations = [dict(s, net_rebalancing_target=demand.get(s["id"],0)) for s in base["stations"]]
            if sum(s["net_rebalancing_target"] != 0 for s in stations) < MIN_ACTIVE_STATIONS:
                break
            data = dict(base, stations=stations)
            ref = certify(data, geometries[region], visits)
            if ref is None:
                break
            cases[group] = data, ref
        if len(cases) != 4:
            continue
        dates.append(day)
        case = f"case_{len(dates):02}"
        frozen[case] = cases
        if len(dates) == CASES_PER_GROUP:
            break
    if len(dates) != CASES_PER_GROUP:
        raise RuntimeError(f"Only {len(dates)} complete date blocks certified from {scanned}")
    for case, groups in frozen.items():
        for group, (data, ref) in groups.items():
            save(output / group / "inputs" / case / "data.json", data)
            by_group[group][case] = ref
    for group, refs in by_group.items():
        save(output / group / "verifier/reference.json", refs)
    save(output / "manifest.json", {
        "upstream": "benchflow-ai/skillsbench@b63b7b2850226b6aa4fb5929a8c1ac7bc4d9a6af",
        "archives": {"nyc": "https://s3.amazonaws.com/tripdata/2014-citibike-tripdata.zip",
                     "chicago": json.loads((chicago_source / "divvy_stations.json").read_text(encoding="utf-8"))["archive"]},
        "fixed_station_state": {"initial_bikes": INITIAL_BIKES, "station_capacity": STATION_CAPACITY},
        "dates_in_case_order": dates, "dates_examined": scanned,
        "dates_available_in_both": len(common_dates),
        "screen": f"First dates in order with >= {MIN_ACTIVE_STATIONS} nonzero station targets and certified unique optimal net in all four cells.",
        "groups": {g: {"region": region, "window": window, "penalty_weight": PENALTY, "cases": len(dates),
                       "stations_per_case": n, "items": len(dates) * (n+1)} for g, region, window in GROUPS}})
    print(len(dates), "complete blocks from", scanned, "dates")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT/"evaluation")
    parser.add_argument("--chicago-source", type=Path, default=ROOT/"source")
    args = parser.parse_args()
    main(args.output, args.chicago_source)
