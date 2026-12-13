#!/usr/bin/env python3
"""Recompute feasibility, hourly totals and costs from case and report JSON only."""

import argparse
import json
import math
from pathlib import Path

CHECKS = ('demand_balance', 'spinning_reserve', 'reserve_deliverability', 'generator_limits',
          'must_run', 'ramping', 'minimum_up_down', 'startup_shutdown_logic',
          'initial_conditions', 'renewable_limits', 'cost_consistency')
STATUSES = ('optimal', 'feasible', 'time_limit_feasible', 'suboptimal_feasible', 'heuristic_feasible')
TOL = 1e-5


def require(ok, context):
    if not ok:
        raise ValueError(context)


def unique_object(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), 'Duplicate JSON key')
    return result


def read_json(path):
    return json.loads(Path(path).read_text(), object_pairs_hook=unique_object)


def vector(values, size):
    return isinstance(values, list) and len(values) == size and all(
        type(x) in (int, float) and math.isfinite(x) for x in values)


def load_case(path):
    c = read_json(path)
    T = c['time_periods']
    require(type(T) is int and T > 0, 'Invalid horizon')
    for label in ('demand', 'reserves'):
        require(vector(c[label], T) and min(c[label]) >= 0, f'Invalid {label} series')
    require(c['thermal_generators'], 'Expected at least one thermal generator')
    for name, g in c['thermal_generators'].items():
        require(g.get('name', name) == name, f'{name}: name disagrees with input key')
        nums = [g[k] for k in ('power_output_minimum', 'power_output_maximum', 'power_output_t0',
                               'ramp_up_limit', 'ramp_down_limit', 'ramp_startup_limit', 'ramp_shutdown_limit')]
        require(all(math.isfinite(x) and x >= 0 for x in nums), f'{name}: invalid MW data')
        low, high, p0 = nums[:3]
        on = g['unit_on_t0']
        require(g['must_run'] in (0, 1) and on in (0, 1), f'{name}: invalid status')
        require(0 <= low <= high and low*on <= p0 <= high*on, f'{name}: invalid capacity or initial MW')
        for k in ('time_up_minimum', 'time_down_minimum', 'time_up_t0', 'time_down_t0'):
            require(type(g[k]) is int and g[k] >= 0, f'{name}: invalid {k}')
        pts = sorted((b['mw'], b['cost']) for b in g['piecewise_production'])
        require(pts and pts[0][0] == low and pts[-1][0] == high and
                all(math.isfinite(y) and y >= 0 for _, y in pts), f'{name}: invalid production curve')
        require(all(x1 < x2 for (x1, _), (x2, _) in zip(pts, pts[1:])), f'{name}: duplicate curve MW')
        slopes = [(y2-y1)/(x2-x1) for (x1, y1), (x2, y2) in zip(pts, pts[1:])]
        require(all(a <= b for a, b in zip(slopes, slopes[1:])), f'{name}: nonconvex cost curve needs a different model')
        tiers = sorted((z['lag'], z['cost']) for z in g['startup'])
        require(all(type(lag) is int and lag >= 0 and math.isfinite(val) and val >= 0 for lag, val in tiers) and
                all(a < b and x <= y for (a, x), (b, y) in zip(tiers, tiers[1:])), f'{name}: invalid or nonmonotone startup tiers')
    for name, g in c['renewable_generators'].items():
        low, high = g['power_output_minimum'], g['power_output_maximum']
        require(g.get('name', name) == name and vector(low, T) and vector(high, T) and
                all(0 <= a <= b for a, b in zip(low, high)), f'{name}: invalid renewable bounds or name')
    return c


def cost_at(points, mw):
    if mw <= points[0][0]:
        return points[0][1]
    for (a, x), (b, y) in zip(points, points[1:]):
        if mw <= b:
            return x + (y-x)*(mw-a)/(b-a)
    return points[-1][1]


def validate(case, report, reserve_ramp_cap=False, check_report=True):
    T = case['time_periods']
    require(report['case_name'] == 'unit_commitment_schedule', 'Wrong case_name')
    for key in ('thermal_generators', 'renewable_generators'):
        names = [g['name'] for g in report[key]]
        require(len(names) == len(set(names)) and set(names) == case[key].keys(), f'{key}: missing, duplicate or extra names')
    costs, startups, shutdowns = [], 0, 0
    therm = report['thermal_generators']
    ren = report['renewable_generators']
    for a in therm:
        g = case['thermal_generators'][a['name']]
        u, v, w, p, r = (a[k] for k in ('commitment', 'startup', 'shutdown', 'production_MW', 'reserve_MW'))
        require(all(vector(vec, T) for vec in (u, v, w, p, r)) and
                all(x in (0, 1) for vec in (u, v, w) for x in vec), f'{a["name"]}: invalid series')
        prev = g['unit_on_t0']
        prev_p = g['power_output_t0']
        age = g['time_up_t0'] if prev else g['time_down_t0']
        points = sorted((b['mw'], b['cost']) for b in g['piecewise_production'])
        tiers = sorted((b['lag'], b['cost']) for b in g['startup']) or [(0, 0)]
        for t, (on, start, stop, mw, res) in enumerate(zip(u, v, w, p, r)):
            where = f'{a["name"]} hour {t+1}'
            require(start == (prev == 0 and on == 1) and stop == (prev == 1 and on == 0), f'{where}: transition mismatch')
            require(not g['must_run'] or on, f'{where}: must-run is offline')
            if on != prev:
                duration = g['time_up_minimum'] if prev else g['time_down_minimum']
                require(age >= duration, f'{where}: insufficient prior time in state ({age} < {duration})')
            require(res >= -TOL and mw >= g['power_output_minimum']*on - TOL and
                    mw + res <= g['power_output_maximum']*on + TOL, f'{where}: online limits or reserve headroom')
            if not on:
                require(abs(mw) <= TOL and abs(res) <= TOL, f'{where}: offline output or reserve')
            if on and prev:
                require(mw + res - prev_p <= g['ramp_up_limit'] + TOL and
                        prev_p - mw <= g['ramp_down_limit'] + TOL, f'{where}: normal ramp')
            if start:
                require(mw + res <= g['ramp_startup_limit'] + TOL, f'{where}: startup capability')
                costs.append(next((cost for lag, cost in reversed(tiers) if lag <= age), tiers[0][1]))
            if stop:
                prior_reserve = r[t-1] if t else 0
                require(prev_p + prior_reserve <= g['ramp_shutdown_limit'] + TOL, f'{where}: shutdown capability')
            if reserve_ramp_cap:
                require(res <= g['ramp_up_limit']*on + TOL, f'{where}: standalone reserve cap')
            if on:
                costs.append(cost_at(points, mw))
            startups += start
            shutdowns += stop
            age = age + 1 if on == prev else 1
            prev, prev_p = on, mw
    for a in ren:
        g = case['renewable_generators'][a['name']]
        p = a['production_MW']
        require(vector(p, T) and all(lo-TOL <= mw <= hi+TOL for lo, mw, hi in zip(
            g['power_output_minimum'], p, g['power_output_maximum'])), f'{a["name"]}: renewable bounds')
    hours, balance, shortfall = [], 0.0, 0.0
    for t, (load, req) in enumerate(zip(case['demand'], case['reserves'])):
        thermal = math.fsum(a['production_MW'][t] for a in therm)
        renew = math.fsum(a['production_MW'][t] for a in ren)
        spin = math.fsum(a['reserve_MW'][t] for a in therm)
        err, miss = abs(thermal + renew - load), max(0.0, req - spin)
        require(err <= TOL and miss <= TOL, f'hour {t+1}: load mismatch {err}, reserve shortfall {miss}')
        balance, shortfall = max(balance, err), max(shortfall, miss)
        hours.append(dict(hour=t+1, demand_MW=load, thermal_generation_MW=thermal,
                          renewable_generation_MW=renew, reserve_requirement_MW=req, scheduled_spinning_reserve_MW=spin))
    summary = dict(objective_cost=math.fsum(costs), time_periods=T, num_thermal_generators=len(therm),
                   num_renewable_generators=len(ren), total_startups=startups, total_shutdowns=shutdowns,
                   max_demand_balance_violation_MW=balance, max_reserve_shortfall_MW=shortfall)
    if check_report:
        declared = report['summary']
        require(declared['solver_status'] in STATUSES, 'Invalid solver status')
        gap = declared['reported_mip_gap']
        require(gap is None or (type(gap) in (float, int) and math.isfinite(gap) and gap >= 0), 'Invalid MIP gap')
        for k, v in summary.items():
            require(math.isclose(v, declared[k], rel_tol=1e-10, abs_tol=TOL), f'Summary mismatch: {k}')
        require(len(report['hourly_summary']) == T, 'Wrong hourly_summary length')
        for expected, found in zip(hours, report['hourly_summary']):
            for k, v in expected.items():
                require(math.isclose(v, found[k], rel_tol=1e-10, abs_tol=TOL), f'Hourly mismatch: hour {expected["hour"]} {k}')
        require(report['constraint_check'] == dict.fromkeys(CHECKS, 'pass'), 'Incorrect check fields')
    return summary, hours


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case')
    parser.add_argument('report')
    parser.add_argument('--reserve-ramp-cap', action='store_true')
    args = parser.parse_args()
    summary, _ = validate(load_case(args.case), read_json(args.report), args.reserve_ramp_cap)
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
