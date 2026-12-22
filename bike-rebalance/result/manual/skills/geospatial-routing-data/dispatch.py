"""Two-truck routing with equal, one-way requests, free depot loads and final inventory bounds."""
import argparse
import itertools
import json
import math
from functools import lru_cache
from pathlib import Path


def miles(a, b):
    x = math.radians(a["latitude"])
    y = math.radians(b["latitude"])
    delta = math.radians(a["longitude"] - b["longitude"])
    cosine = math.sin(x) * math.sin(y) + math.cos(x) * math.cos(y) * math.cos(delta)
    return 3960.0 * math.acos(max(-1.0, min(1.0, cosine)))


def indices(mask):
    while mask:
        bit = mask & -mask
        yield bit.bit_length() - 1
        mask ^= bit


def subsets(nodes, size):
    for group in itertools.combinations(nodes, size):
        yield sum(1 << i for i in group)


def solve(data, save):
    stations = data["stations"]
    targets = {s["net_rebalancing_target"] for s in stations} - {0}
    if len(targets) != 1 or data["vehicle_count"] != 2:
        raise ValueError("Need two trucks and a single nonzero request size and sign")
    target = targets.pop()
    capacity = data["vehicle_capacity"]
    unit = abs(target)
    if capacity % unit or data["penalty_weight"] < 0:
        raise ValueError("Need whole request units per truck and a nonnegative penalty")
    for s in stations:
        boundary = s["station_capacity"] if target > 0 else 0
        if s["initial_bikes"] != boundary or abs(s["net_rebalancing_target"]) > s["station_capacity"]:
            raise ValueError("Pickup sites must start full and delivery sites empty, with enough room for service")
    q = capacity // unit
    price = data["penalty_weight"] * unit
    active = [i for i, s in enumerate(stations) if s["net_rebalancing_target"]]
    nodes = stations + [data["depot"]]
    depot = len(stations)
    distance = [[miles(a, b) if i != j else 0.0 for j, b in enumerate(nodes)]
                for i, a in enumerate(nodes)]
    nearest = min(range(depot), key=lambda i: distance[depot][i])
    empty_cost = 2 * distance[depot][nearest]

    @lru_cache(None)
    def route_cost(remaining, origin=depot):
        if not remaining:
            return distance[origin][depot]
        return min(distance[origin][i] + route_cost(remaining ^ (1 << i), i)
                   for i in indices(remaining))

    def recover(mask, origin=depot):
        order = []
        while mask:
            j = min(indices(mask), key=lambda i: distance[origin][i] + route_cost(mask ^ (1 << i), i))
            order.append(j)
            origin = j
            mask ^= 1 << j
        return order

    # On fixed tours, bike movements are a flow with truck-arc capacities.
    # Discard excess flow, scale by the request size, then integral max flow
    # yields an optimum serving each station either fully or not at all.
    direct = [(empty_cost, 0)]
    for size in range(1, min(q, len(active)) + 1):
        direct.extend((route_cost(m) - price * size, m) for m in subsets(active, size))
    direct.sort()
    best = math.inf
    for a, first in direct:
        if a + direct[0][0] >= best:
            break
        for b, second in direct:
            if a + b >= best:
                break
            if not first & second:
                best = a + b
                pair = (first, second)
                break

    def stops(mask):
        return [(i, target) for i in recover(mask)] if mask else [(nearest, 0)]

    save([stops(mask) for mask in pair])
    # When one truck must serve more than q exclusive requests, it may
    # transfer stock to the other at common stops. Otherwise shortcut the
    # tours to an ordinary disjoint assignment. Reverse signs for delivery.
    # A needs at most two transfers: take its last meeting at or before
    # service q, then the next meeting if its tail still exceeds q.
    max_count = min(len(active), 2 * q)
    spare = best + price * max_count - empty_cost
    if max_count <= q or spare <= 0:
        return
    nearby = [i for i in range(depot) if 2 * distance[depot][i] < spare]
    relevant = [i for i in nearby if i in active]
    active_mask = sum(1 << i for i in active)
    partners = []
    for size in range(1, min(q, len(nearby)) + 1):
        for mask in subsets(nearby, size):
            count = (mask & active_mask).bit_count()
            if size - count <= 2:
                cost = route_cost(mask)
                if cost < spare:
                    partners.append((cost, mask, count))

    def with_transfers(work, meetings, budget):
        # Search only orders cheaper than the incumbent. The unrestricted
        # shortest completion is a lower bound, even before adding meetings.
        overflow = work.bit_count() - q
        optimal_order = None
        shortest = budget
        seen = {}

        def visit(node, remaining, available, load, cost, moves):
            nonlocal shortest, optimal_order
            if cost + route_cost(remaining, node) >= shortest - 1e-11:
                return
            transfer = load + remaining.bit_count() - q
            if transfer <= 0:
                shortest = cost + route_cost(remaining, node)
                optimal_order = moves + [(i, 1) for i in recover(remaining, node)]
                return
            if not available:
                return
            state = (node, remaining, available, load)
            if seen.get(state, math.inf) <= cost:
                return
            seen[state] = cost
            if load:
                amount = min(load, transfer)
                for j in indices(available):
                    visit(j, remaining, available ^ (1 << j), load - amount,
                          cost + distance[node][j], moves + [(j, -amount)])
            if load < q:
                for j in indices(remaining):
                    visit(j, remaining ^ (1 << j), available, load + 1,
                          cost + distance[node][j], moves + [(j, 1)])

        for j in indices(meetings):
            if route_cost(work | (1 << j)) >= budget - 1e-11:
                meetings ^= 1 << j
        if meetings and overflow > 0:
            visit(depot, work, meetings, 0, 0.0, [])
        return shortest, optimal_order

    for n in range(max_count, q, -1):
        options = sorted((cost - price * (n + min(count, 2 * q - n)), mask, min(count, 2 * q - n))
                         for cost, mask, count in partners if mask.bit_count() <= 2 * q - n + 2)
        if not options:
            continue
        for work in subsets(relevant, n):
            lower = route_cost(work)
            for offset, partner, count in options:
                if lower + offset >= best - 1e-11:
                    break
                if work & partner:
                    continue
                cost, moves = with_transfers(work, partner, best - offset)
                if moves is None:
                    continue
                best = cost + offset
                received = {i: -v for i, v in moves if v < 0}
                served = set(list(indices(partner & active_mask))[:count])
                other = [(i, target * (received.get(i, 0) + int(i in served))) for i in recover(partner)]
                save([[(i, target * v) for i, v in moves], other])


def report(data, routes):
    stations = data["stations"]
    totals = {s["id"]: [0, 0] for s in stations}
    assert len(totals) == len(stations) and len(routes) == data["vehicle_count"]
    vehicles = []
    travel = 0.0
    pickup = any(s["net_rebalancing_target"] > 0 for s in stations)
    for number, moves in enumerate(routes, 1):
        start = 0 if pickup else data["vehicle_capacity"]
        load = start
        previous = data["depot"]
        visits = []
        assert moves and len({i for i, _ in moves}) == len(moves)
        for i, change in moves:
            station = stations[i]
            sid = station["id"]
            travel += miles(previous, station)
            previous = station
            up, down = max(change, 0), max(-change, 0)
            load += change
            assert 0 <= load <= data["vehicle_capacity"]
            totals[sid][0] += up
            totals[sid][1] += down
            visits.append(dict(station_id=sid, bikes_picked_up=up, bikes_dropped_off=down, load_after_stop=load))
        travel += miles(previous, data["depot"])
        route = ["depot_start", *(v["station_id"] for v in visits), "depot_end"]
        vehicles.append(dict(vehicle_id=number, start_load=start, end_load=load, route=route, stops=visits))
    rows = []
    for s in stations:
        sid, target = s["id"], s["net_rebalancing_target"]
        up, down = totals[sid]
        net = up - down
        assert 0 <= s["initial_bikes"] - net <= s["station_capacity"]
        rows.append(dict(station_id=sid, net_rebalancing_target=target, total_bikes_picked_up=up,
                         total_bikes_dropped_off=down, net_bike_change=net,
                         unmet_rebalancing_amount=abs(target - net)))
    unmet = sum(s["unmet_rebalancing_amount"] for s in rows)
    penalty = data["penalty_weight"] * unmet
    summary = dict(objective=travel + penalty, travel_distance_miles=travel,
                   total_unmet_rebalancing_amount=unmet, unmet_rebalancing_penalty=penalty)
    return dict(vehicles=vehicles, stations=rows, summary=summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = json.loads(args.data.read_bytes())

    def save(routes):
        decision = report(data, routes)
        tmp = args.output.with_suffix(".tmp")
        tmp.write_text(json.dumps(decision, indent=2) + "\n")
        tmp.replace(args.output)

    solve(data, save)
    result = json.loads(args.output.read_bytes())
    print("Verified", len(result["vehicles"]), "vehicles and", len(result["stations"]), "stations.")
    print("Optimal route search complete.", result["summary"], "Saved", args.output)


if __name__ == "__main__":
    main()
