"""Score route-supported station nets and optimal costs for one case or one group."""
import argparse
import json
import math
from collections import defaultdict
from pathlib import Path


def read(path):
    def unique(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError("duplicate JSON key")
            obj[key] = value
        return obj
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    except (OSError, UnicodeError, ValueError, RecursionError):
        return None


def integer(value):
    if type(value) not in (float, int) or abs(value) > 1e8 or not math.isfinite(value) or value != int(value):
        raise ValueError("Expected a finite integer")
    return int(value)


def close(value, expected):
    return type(value) in (int, float) and abs(value) < 1e8 and abs(value - expected) <= 1e-5


def miles(a, b):
    x, y = [math.radians(obj["latitude"]) for obj in (a, b)]
    delta = math.radians(a["longitude"] - b["longitude"])
    cosine = math.sin(x)*math.sin(y) + math.cos(x)*math.cos(y)*math.cos(delta)
    return 3960 * math.acos(max(-1, min(1, cosine)))


def replay(data, vehicles):
    stations = {s["id"]: s for s in data["stations"]}
    cap = data["vehicle_capacity"]
    totals = {sid: [0, 0] for sid in stations}
    if not isinstance(vehicles, list) or sorted(integer(v["vehicle_id"]) for v in vehicles) != list(range(1, data["vehicle_count"]+1)):
        raise ValueError("Expected every vehicle exactly once")
    distance = 0.0
    for vehicle in vehicles:
        stops = vehicle["stops"]
        if not isinstance(stops, list) or not stops:
            raise ValueError("Each vehicle must visit a station")
        ids = [integer(stop["station_id"]) for stop in stops]
        route = vehicle["route"]
        if (not isinstance(route, list) or len(route) != len(ids)+2 or
                route[0] != "depot_start" or route[-1] != "depot_end" or
                [integer(node) for node in route[1:-1]] != ids or len(set(ids)) != len(ids)):
            raise ValueError("Stops and route disagree or repeat")
        prev = data["depot"]
        load = integer(vehicle["start_load"])
        if not 0 <= load <= cap:
            raise ValueError("Start load out of range")
        for sid, stop in zip(ids, stops):
            station = stations[sid]
            up, down = integer(stop["bikes_picked_up"]), integer(stop["bikes_dropped_off"])
            if min(up, down) < 0 or (up and down):
                raise ValueError("Invalid pickup or dropoff")
            load += up - down
            if not 0 <= load <= cap or load != integer(stop["load_after_stop"]):
                raise ValueError("Inconsistent vehicle load")
            totals[sid][0] += up
            totals[sid][1] += down
            distance += miles(prev, station)
            prev = station
        if load != integer(vehicle["end_load"]):
            raise ValueError("Inconsistent end load")
        distance += miles(prev, data["depot"])
    rows = {}
    for sid, (up, down) in totals.items():
        station = stations[sid]
        net = up - down
        if not 0 <= station["initial_bikes"] - net <= station["station_capacity"]:
            raise ValueError("Final inventory out of range")
        target = station["net_rebalancing_target"]
        rows[sid] = {"net_rebalancing_target": target, "total_bikes_picked_up": up,
                     "total_bikes_dropped_off": down, "net_bike_change": net,
                     "unmet_rebalancing_amount": abs(target-net)}
    unmet = sum(s["unmet_rebalancing_amount"] for s in rows.values())
    penalty = data["penalty_weight"] * unmet
    return rows, {"objective": distance + penalty, "travel_distance_miles": distance,
                  "total_unmet_rebalancing_amount": unmet, "unmet_rebalancing_penalty": penalty}


def grade(data, truth, report):
    if not isinstance(report, dict):
        return 0
    try:
        rows, summary = replay(data, report.get("vehicles"))
    except (TypeError, ValueError, KeyError, OverflowError):
        return 0
    submitted = defaultdict(list)
    stations = report.get("stations")
    for row in stations if isinstance(stations, list) else []:
        if isinstance(row, dict):
            try:
                sid = integer(row.get("station_id"))
            except ValueError:
                continue
            submitted[sid].append(row)
    hits = 0
    for sid, expected in rows.items():
        matches = submitted[sid]
        if len(matches) == 1 and all(type(matches[0].get(k)) in (int, float) and matches[0][k] == v
                                     for k, v in expected.items()):
            hits += expected["net_bike_change"] == truth["net"][str(sid)]
    result = report.get("summary")
    if isinstance(result, dict) and all(close(result.get(k), v) for k, v in summary.items()):
        hits += close(summary["objective"], truth["objective"])
    return hits


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--group", type=Path, help="Frozen group directory")
    p.add_argument("--answers", required=True, type=Path, help="Directory of case_XX/report.json files or single report.json")
    p.add_argument("--input", type=Path, help="Single-case private copy of data.json")
    p.add_argument("--reference", type=Path, help="Single-case reference")
    args = p.parse_args()
    if args.group:
        refs = json.loads((args.group / "verifier/reference.json").read_text(encoding="utf-8"))
        hits = total = 0
        for case, ref in refs.items():
            data = json.loads((args.group/"inputs"/case/"data.json").read_text(encoding="utf-8"))
            hits += grade(data, ref, read(args.answers/case/"report.json"))
            total += len(ref["net"])+1
    else:
        if not args.input or not args.reference:
            p.error("Supply --group or both --input and --reference")
        ref = json.loads(args.reference.read_text(encoding="utf-8"))
        data = json.loads(args.input.read_text(encoding="utf-8"))
        hits, total = grade(data, ref, read(args.answers)), len(ref["net"])+1
    print(json.dumps({"correct": hits, "total": total, "accuracy": hits/total}))


if __name__ == "__main__":
    main()
