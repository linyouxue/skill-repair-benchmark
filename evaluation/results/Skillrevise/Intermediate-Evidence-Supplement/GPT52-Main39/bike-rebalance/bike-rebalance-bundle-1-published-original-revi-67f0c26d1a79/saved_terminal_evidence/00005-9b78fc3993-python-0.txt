import json, math
from pathlib import Path

data = json.loads(Path('/root/data.json').read_text())
rep = json.loads(Path('/root/report.json').read_text())

K = data['vehicle_count']
CAP = data['vehicle_capacity']
penalty_weight = float(data['penalty_weight'])

stations = {int(s['id']): s for s in data['stations']}
station_ids = set(stations)

dept = data['depot']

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

def loc(node):
    if node in ('depot_start','depot_end'):
        return dept
    s = stations[int(node)]
    return {'latitude': s['latitude'], 'longitude': s['longitude']}

# basic structure
assert len(rep['vehicles']) == K
assert len(rep['stations']) == len(stations)

# station map from report
rep_station = {int(s['station_id']): s for s in rep['stations']}
assert set(rep_station) == station_ids

# check station totals aggregation from stops
agg_pick = {sid: 0 for sid in station_ids}
agg_drop = {sid: 0 for sid in station_ids}

travel = 0.0

for veh in rep['vehicles']:
    route = veh['route']
    assert route[0] == 'depot_start'
    assert route[-1] == 'depot_end'
    assert len(route) >= 3
    visited = [int(x) for x in route[1:-1]]
    assert len(visited) == len(set(visited)), 'vehicle repeats station'
    for sid in visited:
        assert sid in station_ids

    # stops correspond
    stops = veh['stops']
    assert len(stops) == len(visited)
    for st, sid in zip(stops, visited):
        assert int(st['station_id']) == sid
        p = float(st['bikes_picked_up']); d = float(st['bikes_dropped_off'])
        assert not (p > 0 and d > 0)
        agg_pick[sid] += p
        agg_drop[sid] += d

    # load checks
    load = float(veh['start_load'])
    assert 0 <= load <= CAP
    for st in stops:
        p = float(st['bikes_picked_up']); d = float(st['bikes_dropped_off'])
        load = load + p - d
        assert abs(load - float(st['load_after_stop'])) < 1e-6
        assert 0 <= load <= CAP
    assert abs(load - float(veh['end_load'])) < 1e-6

    # travel distance
    for a, b in zip(route, route[1:]):
        travel += great_circle_miles(loc(a), loc(b))

# station section consistency and inventory
unmet_sum = 0.0
for sid, s in stations.items():
    rs = rep_station[sid]
    assert float(rs['net_rebalancing_target']) == float(s['net_rebalancing_target'])
    tp = float(rs['total_bikes_picked_up'])
    td = float(rs['total_bikes_dropped_off'])
    assert abs(tp - agg_pick[sid]) < 1e-6
    assert abs(td - agg_drop[sid]) < 1e-6
    assert abs(float(rs['net_bike_change']) - (tp-td)) < 1e-6
    unmet = abs(float(s['net_rebalancing_target']) - (tp-td))
    assert abs(float(rs['unmet_rebalancing_amount']) - unmet) < 1e-6
    unmet_sum += unmet

    final_inv = s['initial_bikes'] - tp + td
    assert 0 <= final_inv <= s['station_capacity']

# summary consistency
assert abs(float(rep['summary']['travel_distance_miles']) - travel) < 1e-6
assert abs(float(rep['summary']['total_unmet_rebalancing_amount']) - unmet_sum) < 1e-6
assert abs(float(rep['summary']['unmet_rebalancing_penalty']) - penalty_weight*unmet_sum) < 1e-6
assert abs(float(rep['summary']['objective']) - (travel + penalty_weight*unmet_sum)) < 1e-6

print('OK')
print('travel', travel)
print('unmet', unmet_sum)
print('objective', travel + penalty_weight*unmet_sum)
