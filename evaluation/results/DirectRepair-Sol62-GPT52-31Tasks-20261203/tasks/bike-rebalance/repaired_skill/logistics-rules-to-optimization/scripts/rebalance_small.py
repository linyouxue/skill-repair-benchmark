#!/usr/bin/env python3
"""Small bike-rebalancing solver: distance bounds plus exact fixed-route service."""

import argparse
from array import array
from heapq import heappop, heappush
from itertools import count
import json
import math
from pathlib import Path
import time


START, END = 'depot_start', 'depot_end'
EPS = 1e-9  # miles/objective units; used only for pruning and validation


def checked_int(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x != int(x):
        raise ValueError(f'expected an integer, got {x!r}')
    return int(x)


def radians(record):
    lat, lon = float(record['latitude']), float(record['longitude'])
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError('latitude or longitude out of range')
    return math.radians(lat), math.radians(lon)


def miles(a, b):
    x, y = a
    X, Y = b
    h = math.sin((x-X)/2)**2 + math.cos(x)*math.cos(X)*math.sin((y-Y)/2)**2
    return 7920.0 * math.asin(math.sqrt(min(1.0, h)))


def bits(mask):
    while mask:
        bit = mask & -mask
        yield bit.bit_length() - 1
        mask ^= bit


class Instance:
    def __init__(self, raw):
        if raw.get('distance_metric', 'great_circle_miles') != 'great_circle_miles':
            raise ValueError('expected the great_circle_miles metric with radius 3960.0')
        stations = raw['stations']
        self.ids = [checked_int(s['id']) for s in stations]
        self.n = len(stations)
        self.k = checked_int(raw['vehicle_count'])
        self.capacity = checked_int(raw['vehicle_capacity'])
        self.weight = float(raw['penalty_weight'])
        self.target = [checked_int(s['net_rebalancing_target']) for s in stations]
        self.stock = [checked_int(s['initial_bikes']) for s in stations]
        self.space = [checked_int(s['station_capacity']) - b for s, b in zip(stations, self.stock)]
        if len(set(self.ids)) != self.n or not self.n or self.k <= 0:
            raise ValueError('need distinct station IDs, a station, and at least one vehicle')
        if min(self.stock + self.space + [self.capacity, self.weight]) < 0 or not math.isfinite(self.weight):
            raise ValueError('invalid stock, capacity, or penalty')
        loc = list(map(radians, stations + [raw['depot']]))
        self.distance = [[miles(a, b) for b in loc] for a in loc]

    def length(self, route):
        cycle = (self.n, *route, self.n)
        return math.fsum(self.distance[i][j] for i, j in zip(cycle, cycle[1:]))


class Circulation:
    def __init__(self, nodes):
        self.graph = [[] for _ in range(nodes + 2)]
        self.excess = [0] * nodes

    def arc(self, u, v, capacity, cost=0):
        # Saturate a negative-cost edge initially, leaving nonnegative residual costs.
        flow = capacity if cost < 0 else 0
        f = [v, capacity - flow, cost, len(self.graph[v])]
        r = [u, flow, -cost, len(self.graph[u])]
        self.graph[u].append(f)
        self.graph[v].append(r)
        if flow:
            self.excess[u] -= flow
            self.excess[v] += flow
        return r  # reverse residual capacity is the final forward flow

    def solve(self):
        g = self.graph
        source, sink = len(g) - 2, len(g) - 1
        left = 0
        for u, excess in enumerate(self.excess):
            if excess > 0:
                self.arc(source, u, excess)
                left += excess
            elif excess < 0:
                self.arc(u, sink, -excess)
        potential = [0] * len(g)
        while left:
            dist = [math.inf] * len(g)
            prev = [None] * len(g)
            dist[source] = 0
            queue = [(0, source)]
            while queue:
                du, u = heappop(queue)
                if du != dist[u]:
                    continue
                for edge in g[u]:
                    v, room, cost, _ = edge
                    if room:
                        dv = du + cost + potential[u] - potential[v]
                        if dv < dist[v]:
                            dist[v] = dv
                            prev[v] = (u, edge)
                            heappush(queue, (dv, v))
            if prev[sink] is None:
                raise RuntimeError('circulation repair infeasible; zero flow should be feasible')
            for v, dv in enumerate(dist):
                if dv != math.inf:
                    potential[v] += dv
            path, v, amount = [], sink, left
            while v != source:
                u, edge = prev[v]
                path.append(edge)
                amount = min(amount, edge[1])
                v = u
            for edge in path:
                edge[1] -= amount
                g[edge[0]][edge[3]][1] += amount
            left -= amount


def service(problem, routes):
    """For fixed routes, optimize all service including cross-vehicle transfers."""
    n, cap = problem.n, problem.capacity
    depot = n
    next_stop = n + 1
    flow = Circulation(next_stop + sum(map(len, routes)))
    for i, goal in enumerate(problem.target):
        for u, v, room, desire in [(depot, i, problem.stock[i], goal),
                                   (i, depot, problem.space[i], -goal)]:
            rewarding = min(room, max(0, desire))
            flow.arc(u, v, rewarding, -1)
            flow.arc(u, v, room - rewarding, +1)
    loads = []
    for route in routes:
        previous = depot
        legs = []
        for i in route:
            stop = next_stop
            next_stop += 1
            legs.append(flow.arc(previous, stop, cap))
            flow.arc(i, stop, cap)
            flow.arc(stop, i, cap)
            previous = stop
        legs.append(flow.arc(previous, depot, cap))
        loads.append(legs)
    flow.solve()
    return [[edge[1] for edge in legs] for legs in loads]


def make_report(problem, routes, loads):
    vehicles, stations = [], []
    pickup = [0] * problem.n
    dropoff = [0] * problem.n
    for vehicle_id, (route, load) in enumerate(zip(routes, loads), 1):
        stops = []
        for i, before, after in zip(route, load, load[1:]):
            p, q = max(after - before, 0), max(before - after, 0)
            pickup[i] += p
            dropoff[i] += q
            stops.append(dict(station_id=problem.ids[i], bikes_picked_up=p,
                              bikes_dropped_off=q, load_after_stop=after))
        vehicles.append(dict(vehicle_id=vehicle_id, start_load=load[0], end_load=load[-1],
                             route=[START, *(problem.ids[i] for i in route), END], stops=stops))
    for i, sid in enumerate(problem.ids):
        net = pickup[i] - dropoff[i]
        goal = problem.target[i]
        stations.append(dict(station_id=sid, net_rebalancing_target=goal, total_bikes_picked_up=pickup[i],
                             total_bikes_dropped_off=dropoff[i], net_bike_change=net,
                             unmet_rebalancing_amount=abs(goal-net)))
    distance = math.fsum(map(problem.length, routes))
    unmet = sum(s['unmet_rebalancing_amount'] for s in stations)
    penalty = problem.weight * unmet
    return dict(summary=dict(objective=distance+penalty, travel_distance_miles=distance,
                             total_unmet_rebalancing_amount=unmet, unmet_rebalancing_penalty=penalty),
                vehicles=vehicles, stations=stations)


def validate(problem, report):
    """Re-read and check the reported IDs, operations, and loads against the input."""
    index = {sid: i for i, sid in enumerate(problem.ids)}
    routes, loads = [], []
    assert [v['vehicle_id'] for v in report['vehicles']] == list(range(1, problem.k + 1))
    for vehicle in report['vehicles']:
        route = vehicle['route']
        ids = route[1:-1]
        assert route[0] == START and route[-1] == END and ids and len(set(ids)) == len(ids)
        assert [s['station_id'] for s in vehicle['stops']] == ids
        routes.append(tuple(index[i] for i in ids))
        load = checked_int(vehicle['start_load'])
        assert 0 <= load <= problem.capacity
        path_loads = [load]
        for stop in vehicle['stops']:
            p = checked_int(stop['bikes_picked_up'])
            q = checked_int(stop['bikes_dropped_off'])
            assert min(p, q) == 0 and max(p, q) >= 0
            load += p - q
            assert load == stop['load_after_stop'] and 0 <= load <= problem.capacity
            path_loads.append(load)
        assert vehicle['end_load'] == load
        loads.append(path_loads)
    derived = make_report(problem, routes, loads)
    assert report['vehicles'] == derived['vehicles'] and report['stations'] == derived['stations']
    for i, station in enumerate(derived['stations']):
        assert -problem.space[i] <= station['net_bike_change'] <= problem.stock[i]
    assert report['summary'].keys() == derived['summary'].keys()
    for key, value in derived['summary'].items():
        assert math.isclose(value, report['summary'][key], rel_tol=0, abs_tol=EPS), key


def distance_dp(problem, deadline):
    n, d = problem.n, problem.distance
    table, tour = [array('d', [math.inf])*n], [0.0]
    for mask in range(1, 1 << n):
        if mask % 128 == 0 and time.monotonic() >= deadline:
            return None
        row = array('d', [math.inf])*n
        total = math.inf
        for i in bits(mask):
            rest = mask ^ (1 << i)
            row[i] = min((table[rest][j] + d[i][j] for j in bits(rest)), default=d[i][n])
            total = min(total, row[i] + d[i][n])
        table.append(row)
        tour.append(total)
    return table, tour


def optimize(problem, seconds, max_queue):
    deadline = time.monotonic() + seconds
    n, d, k = problem.n, problem.distance, problem.k
    if k not in (1, 2) or n > 17:
        raise ValueError('small exact search supports 1–2 vehicles and at most 17 stations')

    penalties = []
    for goal, stock, space in zip(problem.target, problem.stock, problem.space):
        room = stock if goal >= 0 else space
        penalties.append([abs(goal) - min(abs(goal), room, visits * problem.capacity)
                          for visits in range(k+1)])
    unavoidable = sum(row[k] for row in penalties)
    order = sorted(range(n), key=lambda i: (penalties[i][k]-penalties[i][0], -d[i][n]))
    nearest = min(range(n), key=lambda i: d[n][i])
    routes = [(nearest,)] * k
    report = make_report(problem, routes, service(problem, routes))
    fallback_lower = problem.weight * unavoidable + 2 * k * d[n][nearest]
    table = distance_dp(problem, deadline)
    if table is None:
        return report, fallback_lower, 'time_limit_during_distance_dp'
    paths, tour = table
    min_tour = 2 * d[n][nearest]
    serial = count()
    queue = []
    best = report['summary']['objective']
    bound = fallback_lower

    def push(lb, depth, state):
        if lb < best - EPS:
            heappush(queue, (lb, -depth, next(serial), state))

    def consider(routes):
        nonlocal report, best
        candidate = make_report(problem, routes, service(problem, routes))
        if candidate['summary']['objective'] < best:
            report = candidate
            best = report['summary']['objective']

    def nonempty_tour(mask):
        return tour[mask] if mask else min_tour

    def assignment_children(pos, A, B, units):
        i = order[pos]
        bit = 1 << i
        options = [(A, B, 0), (A | bit, B, 1)]
        if k == 2:
            if A != B:  # vehicle labels are interchangeable
                options.append((A, B | bit, 1))
            options.append((A | bit, B | bit, 2))
        for a, b, visits in options:
            if pos+1 == n and (not a or (k == 2 and not b)):
                continue
            u = units + penalties[i][visits] - penalties[i][k]
            lb = nonempty_tour(a) + (nonempty_tour(b) if k == 2 else 0) + problem.weight*u
            yield lb, (pos+1, a, b, u)

    def shortest(mask):
        prefix, last = [], n
        while mask:
            j = min(bits(mask), key=lambda i: d[last][i] + paths[mask][i])
            prefix.append(j)
            mask ^= 1 << j
            last = j
        return tuple(prefix)

    # Cheap incumbent from one complete greedy descent of the assignment tree.
    state = (0, 0, 0, unavoidable)
    for _ in order:
        _, state = min(assignment_children(*state))
    _, A, B, _ = state
    consider([shortest(A), shortest(B)] if k == 2 else [shortest(A)])

    def extend(fixed, prefix, rest, other, length, units):
        last = prefix[-1] if prefix else n
        if rest:
            for j in bits(rest):
                if rest == 1 << j and prefix and prefix[0] > j:
                    continue  # same net service feasible on the reversed route
                L = length + d[last][j]
                lb = L + paths[rest][j] + tour[other] + problem.weight*units
                push(lb, n + len(fixed) + len(prefix) + 1,
                     ('order', fixed, prefix + (j,), rest ^ (1 << j), other, L, units))
        elif other:
            extend(prefix, (), other, 0, length + d[last][n], units)
        else:
            consider([fixed, prefix] if fixed else [prefix])

    push(bound, 0, ('assign', 0, 0, 0, unavoidable))
    while queue:
        frontier_lower = queue[0][0]
        # Earlier pruning may have dropped bounds within EPS of an incumbent.
        bound = max(fallback_lower, min(best - EPS, frontier_lower))
        if frontier_lower >= best - EPS:
            return report, bound, 'optimal_within_tolerance'
        if len(queue) >= max_queue:
            return report, bound, 'frontier_limit'
        if time.monotonic() >= deadline:
            return report, bound, 'time_limit'
        _, depth, _, state = heappop(queue)
        if state[0] == 'order':
            extend(*state[1:])
            continue
        _, pos, A, B, units = state
        if pos == n:
            # Try the shortest orders immediately; the frontier handles alternatives.
            consider([shortest(A), shortest(B)] if k == 2 else [shortest(A)])
            if frontier_lower < best - EPS:
                extend((), (), A, B, 0.0, units)
        else:
            for lb, child in assignment_children(pos, A, B, units):
                push(lb, -depth+1, ('assign', *child))
    return report, max(fallback_lower, best - EPS), 'optimal_within_tolerance'


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('data', type=Path)
    cli.add_argument('report', type=Path)
    cli.add_argument('--seconds', type=float, default=30.0)
    cli.add_argument('--max-queue', type=int, default=250_000)
    args = cli.parse_args()
    if not math.isfinite(args.seconds) or args.seconds <= 0 or args.max_queue <= 0:
        cli.error('limits must be positive and finite')
    if args.data.resolve() == args.report.resolve():
        cli.error('input and output paths must differ')
    problem = Instance(json.loads(args.data.read_text()))
    report, lower, status = optimize(problem, args.seconds, args.max_queue)
    validate(problem, report)
    args.report.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    validate(problem, json.loads(args.report.read_text()))
    print(json.dumps(dict(status=status, objective=report['summary']['objective'], lower_bound=lower,
                          absolute_gap=max(0.0, report['summary']['objective']-lower),
                          travel_distance_miles=report['summary']['travel_distance_miles'],
                          total_unmet_rebalancing_amount=report['summary']['total_unmet_rebalancing_amount'])))


if __name__ == '__main__':
    main()
