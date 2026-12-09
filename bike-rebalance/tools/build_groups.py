"""Build paired city/time holdouts and prove their capacitated optima."""

import argparse
import csv
import itertools
import json
import math
from datetime import date, timedelta
from collections import defaultdict
from pathlib import Path

import numpy as np
from numba import njit
from capacity_routes import support_bounds, shared_bound, shared_exact

ROOT = Path(__file__).resolve().parents[1]
GROUPS = [
    ("group_00", "nyc", "morning"),
    ("group_01", "nyc", "midday"),
    ("group_02", "chicago", "morning"),
    ("group_03", "chicago", "midday"),
]
CASES_PER_GROUP = 10
PENALTY = 0.5
LOT = 5
ELIGIBLE = 16
STATION_CAPACITY = 20


def save(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(
        json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


def distance(a, b):
    la, lb = map(math.radians, [a["latitude"], b["latitude"]])
    lon = math.radians(a["longitude"] - b["longitude"])
    hav = (
        math.sin((la - lb) / 2) ** 2
        + math.cos(la) * math.cos(lb) * math.sin(lon / 2) ** 2
    )
    return 7920 * math.asin(math.sqrt(hav))


@njit
def tour_paths(dist):
    """Held–Karp shortest depot tour of every station subset."""
    n = len(dist) - 1
    size = 1 << n
    path = np.full((size, n), np.inf)
    parent = np.full((size, n), -1, dtype=np.int8)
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
            cost = path[mask, j] + dist[j, n]
            if cost < cycle[mask]:
                cycle[mask], last[mask] = cost, j
    return cycle, parent, last, path


def tours(dist):
    return tour_paths(dist)[:3]


def route(mask, parent, last):
    order = []
    j = int(last[mask])
    while mask:
        order.append(j)
        j, mask = int(parent[mask, j]), mask ^ (1 << j)
    return order


def networks(source):
    original = json.loads((ROOT / "result/upstream/inputs/data.json").read_text())
    divvy = json.loads((source / "divvy_stations.json").read_text(encoding="utf-8"))
    result = {}
    for city, raw in (("nyc", original), ("chicago", divvy)):
        outer = json.loads(
            (source / f"{city}_additional_stations.json").read_text(encoding="utf-8")
        )
        # Preserve SkillsBench field order for the original 15 and five additional stations.
        stations = [
            {k: s[k] for k in ("id", "latitude", "longitude")}
            | {"initial_bikes": LOT, "station_capacity": LOT}
            for s in [*raw["stations"], *outer]
        ]
        result[city] = dict(original, depot=raw["depot"], stations=stations)
    return result


def demand_data(path):
    flows = defaultdict(dict)
    outer = (
        "nyc_additional_counts.csv"
        if path.name == "trip_counts.csv"
        else "chicago_additional_counts.csv"
    )
    spring = (
        "nyc_spring_counts.csv"
        if path.name == "trip_counts.csv"
        else "chicago_spring_counts.csv"
    )
    for part in (path, path.with_name(outer), path.with_name(spring)):
        with part.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                flows[row["date"], row["window"]][int(row["station_id"])] = int(
                    row["arrivals"]
                ) - int(row["departures"])
    # A forecast uses the same two-hour window on three successive calendar days.
    days = sorted({day for day, _ in flows})
    forecasts = {}
    for day in days:
        block = [
            (date.fromisoformat(day) - timedelta(days=i)).isoformat() for i in range(3)
        ]
        if block[-1] < days[0]:
            continue
        for window in ("morning", "midday"):
            counts = [flows.get((d, window), {}) for d in block]
            ids = set().union(*counts)
            forecasts[day, window] = {i: sum(c.get(i, 0) for c in counts) for i in ids}
    return forecasts


def instance(base, flow, direction):
    # Every eligible station requests one lot. Sign and stock are paired across cities.
    ranked = sorted(
        base["stations"], key=lambda s: (-direction * flow.get(s["id"], 0), s["id"])
    )
    requested = {s["id"] for s in ranked[:ELIGIBLE]}
    return dict(
        base,
        stations=[
            dict(
                s,
                station_capacity=STATION_CAPACITY,
                initial_bikes=STATION_CAPACITY if direction == 1 else 0,
                net_rebalancing_target=direction * LOT if s["id"] in requested else 0,
            )
            for s in base["stations"]
        ],
    )


# Original-training-instance bound used by replay_difficulty.py.
def geometry(base):
    stations = base["stations"]
    points = [*stations, base["depot"]]
    cycle, parent, last = tours(
        np.array([[distance(a, b) for b in points] for a in points])
    )
    # A second visit can improve the per-station service bound only if a
    # station can supply or receive more than one truckload.
    hubs = [
        i
        for i, s in enumerate(stations)
        if max(s["initial_bikes"], s["station_capacity"] - s["initial_bikes"])
        > base["vehicle_capacity"]
    ]
    layouts = []
    for k in range(len(hubs) + 1):
        for doubled in itertools.combinations(hubs, k):
            shared = sum(1 << i for i in doubled)
            free = np.array(
                [i for i in range(len(stations)) if i not in doubled], dtype=np.int64
            )
            sets = np.zeros(1 << len(free), dtype=np.int32)
            for j, i in enumerate(free):
                half = 1 << j
                sets[half : 2 * half] = sets[:half] | (1 << int(i))
            layouts.append((shared, free, sets, cycle[sets | shared]))
    return parent, last, cycle, layouts


@njit
def partition(costs, free_gains):
    """For each first truck subset A, minimize the second tour over subsets of its complement."""
    length = len(costs)
    gain = np.zeros(length)
    for j in range(len(free_gains)):
        half = 1 << j
        gain[half : 2 * half] = gain[:half] + free_gains[j]
    solo = costs - gain
    other = solo.copy()
    arg = np.arange(length, dtype=np.int32)
    for j in range(len(free_gains)):
        half = 1 << j
        for block in range(0, length, half * 2):
            for k in range(block, block + half):
                if other[k] < other[k + half]:
                    other[k + half] = other[k]
                    arg[k + half] = arg[k]
    combined = solo + other[::-1]
    return combined, arg


def lower_bound(
    target,
    clipped,
    cap,
    weight,
    geometry,
    reference=None,
    find_witness=False,
    bonus=1e-4,
):
    parent, last, cycle, layouts = geometry
    assert 0 < bonus < weight
    best = float("inf")
    options = []
    index = np.arange(len(target))
    for shared, free, sets, costs in layouts:
        shared_at = (shared >> index) & 1
        quantity = np.clip(clipped, -cap * (1 + shared_at), cap * (1 + shared_at))
        absent = weight * np.abs(target)
        present = weight * np.abs(target - quantity)
        if reference is not None:
            # Reward any station that differs from the proposed GT. One integer
            # unit of service costs at least 0.5, far above this perturbation.
            absent = absent - bonus * (reference != 0)
            present = present - bonus * (quantity != reference)
        gains = absent - present
        fixed = absent.sum() - np.dot(shared_at, gains)
        pair, arg = partition(costs, gains[free])
        candidate = float(pair.min() + fixed)
        if candidate < best - 1e-9:
            best = candidate
            options.clear()
        if find_witness and candidate <= best + 1e-9:
            for a in np.flatnonzero(pair + fixed <= best + 1e-9):
                b = arg[len(arg) - 1 - a]
                left, right = shared | int(sets[a]), shared | int(sets[b])
                if left > right:
                    continue
                net = quantity * (((left | right) >> index) & 1)
                options.append((candidate, left, right, net))
        # Both trucks may visit the same single ordinary station.
        if not shared:
            same = 2 * cycle[1 << index] + absent.sum() - gains
            candidate = float(same.min())
            if candidate < best - 1e-9:
                best = candidate
                options.clear()
            if find_witness and candidate <= best + 1e-9:
                for i in np.flatnonzero(same <= best + 1e-9):
                    mask = 1 << int(i)
                    options.append(
                        (candidate, mask, mask, quantity * ((mask >> index) & 1))
                    )
    return best, options


def capacity_geometry(base):
    points = [*base["stations"], base["depot"]]
    dist = np.array([[distance(a, b) for b in points] for a in points])
    cycle, parents, last, paths = tour_paths(dist)
    bounds = support_bounds(cycle, len(points) - 1, base["vehicle_capacity"] // LOT)
    return (cycle, parents, last, *bounds), dist, paths


def pickup_certificate(d, model, lot=LOT):
    geo, dt, dp = model
    cycle, parents, last, count, dis, uncon, first = geo
    sts = d["stations"]
    n = len(sts)
    cap = d["vehicle_capacity"] // lot
    assert (
        d["vehicle_count"] == 2
        and d["vehicle_capacity"] % lot == 0
        and d["penalty_weight"] == PENALTY
    )
    assert all(
        s["initial_bikes"] == s["station_capacity"] == lot
        and s["net_rebalancing_target"] in (0, lot)
        for s in sts
    )
    active = sum(1 << i for i, s in enumerate(sts) if s["net_rebalancing_target"])
    ids = np.arange(len(cycle))
    ss = ids[((ids & active) == ids) & (count <= 2 * cap)]
    pen = PENALTY * lot * (active.bit_count() - count[ss])
    direct = dis[ss] + pen
    lower = uncon[ss] + pen
    k = int(np.argmin(direct))
    ub = direct[k]
    # On fixed routes the feasible load problem is a single-commodity network.
    # In lot units its polytope has integral vertices. Any different integer
    # bike net requires at least 1/lot weight on vertices of another support.
    # Excess pickups from inactive stations can be removed along flow paths.
    sep = 0.0002
    records = []
    for j in np.flatnonzero(lower <= ub + sep):
        support = int(ss[j])
        penalty = pen[j]
        cost = dis[support]
        exact = None
        if lower[j] < min(ub + sep, direct[j]) - 1.0e-10:
            limit = min(ub + sep - penalty, cost)
            if shared_bound(support, cycle, n, limit) < limit - 1e-10:
                v, order, delta, lens = shared_exact(
                    support, cap, dt, dp, cycle, count, limit
                )
                if lens[0]:
                    cost = v
                    exact = [
                        {
                            "start_load": 0,
                            "stops": [
                                [sts[order[t, i]]["id"], lot * int(delta[t, i])]
                                for i in range(lens[t])
                            ],
                        }
                        for t in range(2)
                    ]
        if exact is None and direct[j] > ub + sep:
            continue
        records.append((cost + penalty, support, exact))
        ub = min(ub, cost + penalty)
    records.sort(key=lambda row: row[0])
    if not records:
        raise AssertionError("Missing feasible disjoint witness")
    opt, support, actions = records[0]
    if len(records) > 1 and records[1][0] - opt <= sep * 0.99:
        return None
    if actions is None:
        a = int(first[support])
        b = support ^ a
        dummy = 1 << int(np.argmin(cycle[1 << np.arange(n)]))
        actions = [
            {
                "start_load": 0,
                "stops": [
                    [sts[i]["id"], lot if m else 0]
                    for i in route(m or dummy, parents, last)
                ],
            }
            for m in (a, b)
        ]
    return {
        "objective": float(opt),
        "net": {str(s["id"]): lot * int((support >> i) & 1) for i, s in enumerate(sts)},
        "other_net_gap_lower_bound": sep * 0.99 / lot,
        "eligible": active.bit_count(),
        "served": support.bit_count(),
        "witness": actions,
    }


def certify(data, geometry):
    """Reduce a full- or empty-stock scenario to the equivalent bounded pickup flow."""
    rows = data["stations"]
    targets = {s["net_rebalancing_target"] for s in rows}
    assert targets in ({0, LOT}, {0, -LOT})
    direction = 1 if LOT in targets else -1
    assert all(
        s["station_capacity"] == STATION_CAPACITY
        and s["initial_bikes"] == (STATION_CAPACITY if direction == 1 else 0)
        for s in rows
    )
    # For pickup, all station nets are nonnegative. Removing surplus source-to-depot
    # flow beyond a target keeps the routes feasible and lowers the penalty.
    # For dropoff, complement each vehicle arc load (Q - load) and negate changes.
    reduced = dict(
        data,
        stations=[
            dict(
                s,
                initial_bikes=LOT,
                station_capacity=LOT,
                net_rebalancing_target=abs(s["net_rebalancing_target"]),
            )
            for s in rows
        ],
    )
    ref = pickup_certificate(reduced, geometry)
    if ref is not None and direction == -1:
        ref["net"] = {k: -q for k, q in ref["net"].items()}
        for truck in ref["witness"]:
            truck["start_load"] = data["vehicle_capacity"] - truck["start_load"]
            truck["stops"] = [[sid, -q] for sid, q in truck["stops"]]
    return ref


def group_directory(evaluation, group):
    if group == "group_00" and evaluation.resolve() == (ROOT / "evaluation").resolve():
        return ROOT / "source" / group
    return evaluation / group


def main(out, src):
    bases = networks(src)
    geometries = {r: capacity_geometry(b) for r, b in bases.items()}
    flows = {
        r: demand_data(src / name)
        for r, name in [
            ("nyc", "trip_counts.csv"),
            ("chicago", "divvy_trip_counts.csv"),
        ]
    }
    samples = [("2014-01-09", 1), ("2014-01-12", -1)]

    def key(data):
        return tuple((s["id"], s["net_rebalancing_target"]) for s in data["stations"])

    seen = {
        key(instance(bases[r], flows[r][day, w], direction))
        for _, r, w in GROUPS
        for day, direction in samples
    }
    dates = []
    frozen = {g: {} for g, _, _ in GROUPS}
    common = sorted({d for d, w in flows["nyc"]} & {d for d, w in flows["chicago"]})
    for day in common:
        if (
            day < "2014-04-03"
            or dates
            and (date.fromisoformat(day) - date.fromisoformat(dates[-1])).days < 3
        ):
            continue
        direction = 1 if len(dates) % 2 == 0 else -1
        batch = {}
        new_keys = set()
        for group, region, window in GROUPS:
            observed = flows[region][day, window]
            if sum(q != 0 for q in observed.values()) < 4:
                break
            data = instance(bases[region], observed, direction)
            fingerprint = key(data)
            if fingerprint in new_keys or fingerprint in seen:
                break
            new_keys.add(fingerprint)
            ref = certify(data, geometries[region])
            if ref is None:
                break
            batch[group] = data, ref
        if len(batch) != len(GROUPS):
            continue
        dates.append(day)
        seen.update(new_keys)
        case = f"case_{len(dates):02}"
        for group, pair in batch.items():
            frozen[group][case] = pair
        print("certified", day, case, flush=True)
        if len(dates) == CASES_PER_GROUP:
            break
    if len(dates) != CASES_PER_GROUP:
        raise ValueError(f"Only {len(dates)} matched windows")
    for group, rows in frozen.items():
        folder = group_directory(out, group)
        for case, (data, _) in rows.items():
            save(folder / "inputs" / case / "data.json", data)
        save(folder / "verifier/reference.json", {case: ref for case, (_, ref) in rows.items()})
    if out.resolve() == (ROOT / "evaluation").resolve():
        split = json.loads((out / "splits.json").read_text(encoding="utf-8"))
        data, ref = frozen[split["training_group"]][split["diagnosis_case"]]
        for path in ("environment/data.json", "verifier/data.json"):
            save(ROOT / path, data)
        save(ROOT / "verifier/reference.json", ref)
    save(
        out / "manifest.json",
        {
            "version": "paired-directional-capacity-2",
            "upstream": "benchflow-ai/skillsbench@b63b7b2850226b6aa4fb5929a8c1ac7bc4d9a6af",
            "archives": {
                "nyc": "https://s3.amazonaws.com/tripdata/2014-citibike-tripdata.zip",
                "chicago": "https://divvy-tripdata.s3.amazonaws.com/Divvy_Stations_Trips_2014_Q1Q2.zip",
            },
            "development_dates": {r: [d for d, _ in samples] for r in bases},
            "dates_in_case_order": dates,
            "directions_in_case_order": [
                "pickup" if i % 2 == 0 else "dropoff" for i in range(len(dates))
            ],
            "stations_per_case": 20,
            "station_capacity": STATION_CAPACITY,
            "active_stations": ELIGIBLE,
            "bikes_per_active_station": LOT,
            "screen": "First ten jointly certifiable and input-distinct three-day blocks from April 3, with at least four nonzero observed station flows in each city/window, at least three days apart. No solver replay scores used. Development and prior frozen inputs used first-quarter dates.",
            "groups": {
                g: dict(
                    region=r,
                    window=w,
                    penalty_weight=PENALTY,
                    cases=CASES_PER_GROUP,
                    stations_per_case=len(bases[r]["stations"]),
                    items=CASES_PER_GROUP * (1 + len(bases[r]["stations"])),
                )
                for g, r, w in GROUPS
            },
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "evaluation")
    parser.add_argument(
        "--source", "--chicago-source", type=Path, default=ROOT / "source"
    )
    args = parser.parse_args()
    main(args.output, args.source)
