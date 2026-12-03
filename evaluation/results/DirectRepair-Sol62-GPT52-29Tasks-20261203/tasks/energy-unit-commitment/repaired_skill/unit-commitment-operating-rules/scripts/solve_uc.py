#!/usr/bin/env python3
"""Solve a one-hour-period, single-zone UC case with SciPy/HiGHS.

Supported JSON keys and operating assumptions are described in the skill.
This is a complete model for that schema, not for arbitrary UC variants.
"""

import argparse
import json
import math
from pathlib import Path

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from validate_uc import CHECKS, load_case, validate

INF = np.inf


class Model:
    def __init__(self):
        self.lb, self.ub, self.c, self.integer = [], [], [], []
        self.i, self.j, self.a, self.lo, self.hi = [], [], [], [], []

    def variables(self, shape, lo=0, hi=INF, cost=0, integer=False):
        n = len(self.c)
        idx = np.arange(n, n + math.prod(shape)).reshape(shape)
        for target, value in ((self.lb, lo), (self.ub, hi),
                              (self.c, cost), (self.integer, int(integer))):
            target.extend(np.broadcast_to(value, shape).ravel())
        return idx

    def row(self, terms, lo=-INF, hi=INF):
        for col, coef in terms:
            if not isinstance(col, (int, np.integer)) or not 0 <= col < len(self.c):
                raise IndexError(f'Invalid variable index {col!r}')
            if coef:
                self.i.append(len(self.lo))
                self.j.append(col)
                self.a.append(coef)
        self.lo.append(lo)
        self.hi.append(hi)

    def fix(self, idx, value):
        if not self.lb[idx] <= value <= self.ub[idx]:
            raise ValueError('Conflicting initial or must-run commitment')
        self.lb[idx] = self.ub[idx] = value

    def solve(self, seconds, gap, quiet):
        matrix = coo_matrix((self.a, (self.i, self.j)), shape=(len(self.lo), len(self.c))).tocsc()
        return milp(self.c, integrality=self.integer, bounds=Bounds(self.lb, self.ub),
                    constraints=LinearConstraint(matrix, self.lo, self.hi),
                    options={'time_limit': seconds, 'mip_rel_gap': gap, 'disp': not quiet})


def formulate(case, reserve_ramp_cap=False):
    T = case['time_periods']
    thermal = list(case['thermal_generators'].values())
    renewable = list(case['renewable_generators'].values())
    m = Model()
    shape = (len(thermal), T)
    u = m.variables(shape, hi=1, integer=True)
    v = m.variables(shape, hi=1)
    w = m.variables(shape, hi=1)
    p = m.variables(shape)
    r = m.variables(shape)
    f = m.variables(shape, lo=-INF, cost=1)
    q = m.variables((len(renewable), T),
                    lo=np.array([g['power_output_minimum'] for g in renewable]).reshape(-1, T),
                    hi=np.array([g['power_output_maximum'] for g in renewable]).reshape(-1, T))

    for j, g in enumerate(thermal):
        low, high = g['power_output_minimum'], g['power_output_maximum']
        ru, rd = g['ramp_up_limit'], g['ramp_down_limit']
        su, sd = g['ramp_startup_limit'], g['ramp_shutdown_limit']
        UT, DT = g['time_up_minimum'], g['time_down_minimum']
        u0, p0 = g['unit_on_t0'], g['power_output_t0']
        d0 = g['time_down_t0']
        left = max(0, (UT - g['time_up_t0']) if u0 else (DT - d0))
        for t in range(min(T, left)):
            m.fix(u[j, t], u0)
        if g['must_run']:
            for t in range(T):
                m.fix(u[j, t], 1)
        pts = sorted((b['mw'], b['cost']) for b in g['piecewise_production'])
        lines = []
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            slope = (y2 - y1) / (x2 - x1)
            lines.append((slope, y1 - slope * x1))
        if not lines:  # fixed-output unit with a single breakpoint
            lines = [(0, pts[0][1])]
        tiers = sorted((z['lag'], z['cost']) for z in g['startup']) or [(0, 0)]
        startup_adders = [(lag, price - prev_price) for (_, prev_price), (lag, price)
                          in zip(tiers, tiers[1:]) if price > prev_price]
        for t in range(T):
            on, start, stop, power, reserve, fuel = (a[j, t] for a in (u, v, w, p, r, f))
            prev = [(u[j, t - 1], -1)] if t else []
            rhs = 0 if t else u0
            m.row([(on, 1), (start, -1), (stop, 1)] + prev, lo=rhs, hi=rhs)
            # These windows include t, so v <= u and w <= 1-u even if a duration is zero.
            m.row([(k, 1) for k in v[j, max(0, t - max(1, UT) + 1):t+1]] + [(on, -1)], hi=0)
            m.row([(k, 1) for k in w[j, max(0, t - max(1, DT) + 1):t+1]] + [(on, 1)], hi=1)
            m.row([(power, -1), (on, low)], hi=0)
            cap = [(power, 1), (reserve, 1), (on, -high)]
            up_cap, down_cap = max(0, high - su), max(0, high - sd)
            if t+1 < T and UT >= 2:
                m.row(cap + [(start, up_cap), (w[j, t+1], down_cap)], hi=0)
            else:
                m.row(cap + [(start, up_cap)], hi=0)
                if t+1 < T and down_cap:
                    m.row(cap + [(w[j, t+1], down_cap)], hi=0)
            # Both transitions have a known minimum signed movement in the
            # opposite direction. Capture it to tighten fractional commitments.
            up = [(power, 1), (reserve, 1), (start, -su), (stop, ru + low)]
            down = [(power, -1), (on, -rd), (stop, -sd), (start, rd + low)]
            if t:
                m.row(up + [(p[j, t-1], -1), (u[j, t-1], -ru)], hi=0)
                m.row(down + [(p[j, t-1], 1)], hi=0)
            else:
                m.row(up, hi=p0 + ru*u0)
                m.row(down, hi=-p0)
            if reserve_ramp_cap:
                m.row([(reserve, 1), (on, -ru)], hi=0)
            for slope, intercept in lines:
                m.row([(fuel, -1), (power, slope), (on, intercept)], hi=0)
            m.c[start] = tiers[0][1]
            for lag, delta in startup_adders:
                # Charge the adder at a start unless a shutdown was strictly less than lag
                # hours ago, including the synthetic pre-horizon shutdown when relevant.
                if not u0 and t + d0 < lag:
                    continue
                adder, = m.variables((1,), hi=1, cost=delta)
                m.row([(start, 1), (adder, -1)] +
                      [(k, -1) for k in w[j, max(0, t-lag+1):t]], hi=0)

    for t, (load, req) in enumerate(zip(case['demand'], case['reserves'])):
        m.row([(k, 1) for k in p[:, t]] + [(k, 1) for k in q[:, t]], lo=load, hi=load)
        # Reserve is unpriced and independently reducible, so equality is lossless.
        m.row([(k, 1) for k in r[:, t]], lo=req, hi=req)
    return m, (u, v, w, p, r, q)


def build_report(case, result, indexes, reserve_ramp_cap=False):
    if result.x is None or result.status not in (0, 1):
        raise RuntimeError(f'No usable incumbent: {result.message}')
    u, v, w, p, r, q = [result.x[idx] for idx in indexes]
    if any(np.max(np.abs(a - np.rint(a))) > 1e-5 for a in (u, v, w)):
        raise ValueError('Commitment or transitions are not sufficiently integral')
    u, v, w = (np.rint(a).astype(int) for a in (u, v, w))
    p = np.where(u, p, 0.0)
    r = np.where(u, np.maximum(r, 0), 0.0)
    # Avoid decimal rounding of feasible MW quantities; report raw double precision.
    status = 'optimal' if result.status == 0 else (
        'time_limit_feasible' if 'time limit' in result.message.lower() else 'suboptimal_feasible')
    report = dict(case_name='unit_commitment_schedule', summary=dict(solver_status=status),
                  thermal_generators=[], renewable_generators=[])
    for j, name in enumerate(case['thermal_generators']):
        report['thermal_generators'].append(dict(name=name, commitment=u[j].tolist(),
            startup=v[j].tolist(), shutdown=w[j].tolist(), production_MW=p[j].tolist(), reserve_MW=r[j].tolist()))
    for j, name in enumerate(case['renewable_generators']):
        report['renewable_generators'].append(dict(name=name, production_MW=q[j].tolist()))
    values, hours = validate(case, report, reserve_ramp_cap=reserve_ramp_cap, check_report=False)
    cost = values['objective_cost']
    if not math.isclose(cost, result.fun, rel_tol=1e-8, abs_tol=1e-5):
        raise ValueError(f'Cost model mismatch: report {cost}, solver {result.fun}')
    bound = getattr(result, 'mip_dual_bound', None)
    gap = None if bound is None or not math.isfinite(bound) else max(0.0, (cost - bound) / max(abs(cost), 1e-10))
    report['summary'].update(values, reported_mip_gap=gap)
    report.update(hourly_summary=hours, constraint_check=dict.fromkeys(CHECKS, 'pass'))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('--time-limit', type=float, default=180)
    parser.add_argument('--gap', type=float, default=0.002)
    parser.add_argument('--reserve-ramp-cap', action='store_true', help='add an explicit r <= RU*u cap, if specified')
    parser.add_argument('--quiet', action='store_true')
    args = parser.parse_args()
    if not math.isfinite(args.time_limit) or args.time_limit <= 0 or not 0 <= args.gap < 1:
        parser.error('require a finite positive time limit and 0 <= gap < 1')
    if args.case.resolve() == args.report.resolve():
        parser.error('report must not overwrite the case')
    case = load_case(args.case)
    model, indexes = formulate(case, args.reserve_ramp_cap)
    result = model.solve(args.time_limit, args.gap, args.quiet)
    print(result.message, 'incumbent:', result.fun, 'bound:', getattr(result, 'mip_dual_bound', None), flush=True)
    report = build_report(case, result, indexes, args.reserve_ramp_cap)
    # Read the serialized payload through the same report-only checker before publication.
    payload = json.dumps(report, indent=2, allow_nan=False) + '\n'
    validate(case, json.loads(payload), reserve_ramp_cap=args.reserve_ramp_cap)
    temp = args.report.with_suffix(args.report.suffix + '.tmp')
    temp.write_text(payload)
    temp.replace(args.report)
    print(json.dumps(report['summary'], indent=2))


if __name__ == '__main__':
    main()
