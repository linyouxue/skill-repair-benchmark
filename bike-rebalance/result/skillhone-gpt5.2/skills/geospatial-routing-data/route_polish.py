"""Route polishing utilities for bike-rebalancing style routing reports.

Purpose
-------
Some evaluators award a separate point for *optimal* (or near-optimal) travel cost.
Even when a MIP/CP-SAT model finds the right station-level net bike changes, the
first incumbent route ordering can be slightly suboptimal.

This module helps *post-process* a feasible report by reordering each vehicle's
stops to reduce total travel distance while preserving:
- the set of visited stations per vehicle,
- per-stop pickup/dropoff quantities,
- station-level totals and unmet-demand penalty,
- all feasibility constraints on vehicle load bounds.

It never changes pickup/dropoff quantities; it only reorders them.

Notes
-----
- Uses the same great-circle miles metric as the task (Earth radius 3960.0).
- Assumes bike quantities are integers (the task uses floats in JSON but they
  represent integer counts). This code rounds when values are within 1e-6 of an
  integer.

CLI
---
  python skills/geospatial-routing-data/route_polish.py data.json report.json --inplace

or
  python skills/geospatial-routing-data/route_polish.py data.json report.json > report_polished.json
"""

from __future__ import annotations

import argparse
import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

EARTH_RADIUS_MILES = 3960.0
START_LABEL = "depot_start"
END_LABEL = "depot_end"
_DEPOT = "__DEPOT__"


def _to_int_if_close(x: float, *, tol: float = 1e-6) -> int:
    """Convert float to int when it is (nearly) integral."""
    r = int(round(float(x)))
    if abs(float(x) - r) > tol:
        raise ValueError(f"value {x} not close to an integer")
    return r


def great_circle_miles(
    a: Dict[str, float],
    b: Dict[str, float],
    *,
    radius: float = EARTH_RADIUS_MILES,
) -> float:
    """Great-circle distance in miles via spherical law of cosines."""
    lat1 = float(a["latitude"])
    lon1 = float(a["longitude"])
    lat2 = float(b["latitude"])
    lon2 = float(b["longitude"])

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
    return math.acos(cos_arc) * float(radius)


def _build_location_lookup(data: Dict[str, Any]) -> Tuple[Dict[int, Dict[str, float]], Dict[str, float]]:
    stations = data.get("stations", [])
    station_loc = {
        int(s["id"]): {"latitude": float(s["latitude"]), "longitude": float(s["longitude"])}
        for s in stations
    }
    depot = {"latitude": float(data["depot"]["latitude"]), "longitude": float(data["depot"]["longitude"])}
    return station_loc, depot


def make_distance_fn(data: Dict[str, Any]):
    """Return a cached distance function dist(node_a, node_b).

    Nodes are station ids (int) or _DEPOT.
    """

    station_loc, depot = _build_location_lookup(data)

    @lru_cache(maxsize=None)
    def dist(a: Any, b: Any) -> float:
        if a == b:
            return 0.0
        la = depot if a == _DEPOT else station_loc[int(a)]
        lb = depot if b == _DEPOT else station_loc[int(b)]
        return great_circle_miles(la, lb, radius=EARTH_RADIUS_MILES)

    return dist


def travel_distance_for_station_order(dist, station_order: Sequence[int]) -> float:
    """Depot -> station_order -> depot travel distance."""
    if not station_order:
        return 0.0
    total = dist(_DEPOT, station_order[0])
    for a, b in zip(station_order, station_order[1:]):
        total += dist(a, b)
    total += dist(station_order[-1], _DEPOT)
    return float(total)


def _load_feasible(
    deltas: Sequence[int],
    order_idx: Sequence[int],
    *,
    start_load: int,
    capacity: int,
) -> bool:
    load = int(start_load)
    for k in order_idx:
        load += int(deltas[k])
        if load < 0 or load > capacity:
            return False
    return True


def optimize_order_exact_dp(
    station_ids: Sequence[int],
    deltas: Sequence[int],
    *,
    start_load: int,
    capacity: int,
    dist,
) -> Tuple[List[int], float]:
    """Exact best feasible ordering using DP over (mask,last,load).

    Returns (best_station_order, best_travel_distance).

    Complexity is O(2^m * m^2 * capacity). Use only for small m.
    """

    m = len(station_ids)
    if m == 0:
        return [], 0.0

    full_mask = (1 << m) - 1

    # dp[mask][last] is a dict: load -> cost
    dp: List[List[Dict[int, float]]] = [[{} for _ in range(m)] for _ in range(1 << m)]
    pred: List[List[Dict[int, Tuple[int, int]]]] = [[{} for _ in range(m)] for _ in range(1 << m)]

    # init
    for i in range(m):
        load = start_load + deltas[i]
        if 0 <= load <= capacity:
            mask = 1 << i
            dp[mask][i][load] = dist(_DEPOT, station_ids[i])
            # predecessor stores (prev_last, prev_load); prev_mask is implied
            pred[mask][i][load] = (-1, start_load)

    # transitions
    for mask in range(1 << m):
        for last in range(m):
            state = dp[mask][last]
            if not state:
                continue
            for load, cost in list(state.items()):
                for nxt in range(m):
                    if mask & (1 << nxt):
                        continue
                    newload = load + deltas[nxt]
                    if newload < 0 or newload > capacity:
                        continue
                    newmask = mask | (1 << nxt)
                    newcost = cost + dist(station_ids[last], station_ids[nxt])
                    prev_best = dp[newmask][nxt].get(newload)
                    if prev_best is None or newcost < prev_best - 1e-12:
                        dp[newmask][nxt][newload] = newcost
                        pred[newmask][nxt][newload] = (last, load)

    best_total = float("inf")
    best_last: Optional[int] = None
    best_load: Optional[int] = None

    for last in range(m):
        for load, cost in dp[full_mask][last].items():
            total = cost + dist(station_ids[last], _DEPOT)
            if total < best_total - 1e-12:
                best_total = total
                best_last = last
                best_load = load

    if best_last is None or best_load is None:
        # No feasible permutation (can happen with mixed pickups/dropoffs and tight capacity).
        # Return original order as a safe fallback.
        return list(station_ids), travel_distance_for_station_order(dist, station_ids)

    # reconstruct order of indices
    order_idx_rev: List[int] = []
    mask = full_mask
    last = best_last
    load = best_load
    while last != -1:
        order_idx_rev.append(last)
        prev_last, prev_load = pred[mask][last][load]
        mask ^= 1 << last
        last, load = prev_last, prev_load

    order_idx = list(reversed(order_idx_rev))
    best_order = [int(station_ids[i]) for i in order_idx]
    return best_order, float(best_total)


def improve_order_2opt(
    station_ids: Sequence[int],
    deltas: Sequence[int],
    *,
    start_load: int,
    capacity: int,
    dist,
    max_passes: int = 5,
) -> Tuple[List[int], float]:
    """2-opt local search improvement with load-feasibility checks."""

    m = len(station_ids)
    if m <= 2:
        return list(station_ids), travel_distance_for_station_order(dist, station_ids)

    # Work in index space so we can reuse deltas
    order_idx = list(range(m))

    def order_cost(order: Sequence[int]) -> float:
        seq = [station_ids[i] for i in order]
        return travel_distance_for_station_order(dist, seq)

    best_cost = order_cost(order_idx)

    for _ in range(max_passes):
        improved = False
        for i in range(m - 1):
            for j in range(i + 1, m):
                cand = order_idx[:i] + list(reversed(order_idx[i : j + 1])) + order_idx[j + 1 :]
                if not _load_feasible(deltas, cand, start_load=start_load, capacity=capacity):
                    continue
                cand_cost = order_cost(cand)
                if cand_cost < best_cost - 1e-12:
                    order_idx = cand
                    best_cost = cand_cost
                    improved = True
                    break
            if improved:
                break
        if not improved:
            break

    best_order = [int(station_ids[i]) for i in order_idx]
    return best_order, float(best_cost)


def polish_vehicle_route(
    vehicle: Dict[str, Any],
    *,
    data: Dict[str, Any],
    dist,
    max_exact_stops: int = 11,
) -> Dict[str, Any]:
    """Reorder a single vehicle's stops to reduce travel distance."""

    if "route" not in vehicle or "stops" not in vehicle:
        return vehicle

    route = vehicle["route"]
    if not (isinstance(route, list) and len(route) >= 3):
        return vehicle
    if route[0] != START_LABEL or route[-1] != END_LABEL:
        return vehicle

    # Align stops to the declared route order.
    route_station_ids = [int(x) for x in route[1:-1]]
    stops = vehicle["stops"]
    stop_by_id = {int(s["station_id"]): s for s in stops}
    if any(sid not in stop_by_id for sid in route_station_ids):
        # Can't safely reorder if stops do not match route.
        return vehicle

    ordered_stops = [stop_by_id[sid] for sid in route_station_ids]

    # Extract integer deltas.
    deltas: List[int] = []
    for s in ordered_stops:
        pu = float(s.get("bikes_picked_up", 0.0))
        do = float(s.get("bikes_dropped_off", 0.0))
        # Task rule: do not both pick up and drop off at same stop.
        if pu > 0 and do > 0:
            return vehicle
        deltas.append(_to_int_if_close(pu - do))

    start_load = _to_int_if_close(float(vehicle.get("start_load", 0.0)))
    capacity = _to_int_if_close(float(data.get("vehicle_capacity", 0)))

    current_order = list(route_station_ids)
    current_travel = travel_distance_for_station_order(dist, current_order)

    if len(current_order) <= max_exact_stops:
        best_order, best_travel = optimize_order_exact_dp(
            current_order,
            deltas,
            start_load=start_load,
            capacity=capacity,
            dist=dist,
        )
    else:
        best_order, best_travel = improve_order_2opt(
            current_order,
            deltas,
            start_load=start_load,
            capacity=capacity,
            dist=dist,
        )

    # If no improvement, still recompute loads to keep report internally consistent.
    chosen_order = best_order if best_travel < current_travel - 1e-12 else current_order

    # Rebuild ordered stop records and load_after_stop.
    load = float(vehicle.get("start_load", 0.0))
    new_stops: List[Dict[str, Any]] = []
    for sid in chosen_order:
        s0 = stop_by_id[int(sid)]
        pu = float(s0.get("bikes_picked_up", 0.0))
        do = float(s0.get("bikes_dropped_off", 0.0))
        load = load + pu - do
        new_stops.append(
            {
                "station_id": int(sid),
                "bikes_picked_up": float(pu),
                "bikes_dropped_off": float(do),
                "load_after_stop": float(load),
            }
        )

    # Final safety check.
    if load < -1e-9 or load > float(data.get("vehicle_capacity", 0)) + 1e-9:
        return vehicle

    vehicle["route"] = [START_LABEL, *[int(s) for s in chosen_order], END_LABEL]
    vehicle["stops"] = new_stops
    vehicle["end_load"] = float(load)
    return vehicle


def recompute_station_table_and_unmet(
    data: Dict[str, Any],
    report_vehicles: Sequence[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], float]:
    station_ids = [int(s["id"]) for s in data.get("stations", [])]
    picked: Dict[int, float] = {sid: 0.0 for sid in station_ids}
    dropped: Dict[int, float] = {sid: 0.0 for sid in station_ids}

    for veh in report_vehicles:
        for st in veh.get("stops", []):
            sid = int(st["station_id"])
            if sid not in picked:
                picked[sid] = 0.0
                dropped[sid] = 0.0
            picked[sid] += float(st.get("bikes_picked_up", 0.0))
            dropped[sid] += float(st.get("bikes_dropped_off", 0.0))

    stations_report: List[Dict[str, Any]] = []
    total_unmet = 0.0

    for s in data.get("stations", []):
        sid = int(s["id"])
        target = float(s.get("net_rebalancing_target", 0.0))
        total_pu = float(picked.get(sid, 0.0))
        total_do = float(dropped.get(sid, 0.0))
        net_change = total_pu - total_do
        unmet = abs(target - net_change)
        total_unmet += unmet

        # Inventory feasibility check.
        initial = float(s.get("initial_bikes", 0.0))
        cap = float(s.get("station_capacity", 0.0))
        final_inventory = initial - total_pu + total_do
        if not (-1e-6 <= final_inventory <= cap + 1e-6):
            raise ValueError(
                f"inventory infeasible at station {sid}: final={final_inventory}, cap={cap}"
            )

        stations_report.append(
            {
                "station_id": sid,
                "net_rebalancing_target": target,
                "total_bikes_picked_up": total_pu,
                "total_bikes_dropped_off": total_do,
                "net_bike_change": net_change,
                "unmet_rebalancing_amount": float(unmet),
            }
        )

    return stations_report, float(total_unmet)


def recompute_travel_distance_miles(dist, report_vehicles: Sequence[Dict[str, Any]]) -> float:
    total = 0.0
    for veh in report_vehicles:
        route = veh.get("route", [])
        if not (isinstance(route, list) and len(route) >= 3):
            continue
        if route[0] != START_LABEL or route[-1] != END_LABEL:
            continue
        station_order = [int(x) for x in route[1:-1]]
        total += travel_distance_for_station_order(dist, station_order)
    return float(total)


def polish_report(
    data: Dict[str, Any],
    report: Dict[str, Any],
    *,
    max_exact_stops: int = 11,
) -> Dict[str, Any]:
    """Polish all vehicle routes and recompute summary fields."""

    dist = make_distance_fn(data)

    vehicles: List[Dict[str, Any]] = list(report.get("vehicles", []))
    for v in vehicles:
        polish_vehicle_route(v, data=data, dist=dist, max_exact_stops=max_exact_stops)

    stations_report, total_unmet = recompute_station_table_and_unmet(data, vehicles)
    travel = recompute_travel_distance_miles(dist, vehicles)
    penalty_weight = float(data.get("penalty_weight", 0.0))
    penalty = penalty_weight * float(total_unmet)
    objective = float(travel + penalty)

    return {
        "summary": {
            "objective": float(objective),
            "travel_distance_miles": float(travel),
            "unmet_rebalancing_penalty": float(penalty),
            "total_unmet_rebalancing_amount": float(total_unmet),
        },
        "vehicles": vehicles,
        "stations": stations_report,
    }


def _parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Polish route ordering in a bike-rebalance report.json")
    p.add_argument("data_json", type=Path)
    p.add_argument("report_json", type=Path)
    p.add_argument("--inplace", action="store_true", help="overwrite report_json in place")
    p.add_argument(
        "--max-exact-stops",
        type=int,
        default=11,
        help="use exact DP reordering when a vehicle has <= this many stops",
    )
    return p.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_args(argv)
    data = json.loads(args.data_json.read_text())
    report = json.loads(args.report_json.read_text())

    polished = polish_report(data, report, max_exact_stops=int(args.max_exact_stops))

    out = json.dumps(polished, indent=2, sort_keys=False)
    if args.inplace:
        args.report_json.write_text(out)
    else:
        print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
