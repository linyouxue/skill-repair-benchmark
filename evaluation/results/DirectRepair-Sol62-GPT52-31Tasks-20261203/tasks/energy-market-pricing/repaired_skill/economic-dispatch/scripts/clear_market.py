#!/usr/bin/env python3
"""Clear a DC energy/reserve market before and after a single RATE_A increase."""

import argparse
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'dc-power-flow' / 'scripts'))
from build_b_matrix import MODELS, branch_parameters, build_dc_matrices


NEAR_LIMIT = 0.99


def target_index(branches, endpoints):
    pair = set(endpoints)
    matches = [i for i, br in enumerate(branches) if br[10] > 0 and set(br[:2]) == pair]
    if len(matches) != 1 or branches[matches[0]][5] <= 0:
        raise ValueError('Expected one in-service target branch with a positive RATE_A; '
                         'disambiguate parallel circuits before proceeding')
    return matches[0]


def polynomial_coefficients(row):
    """Return c2, c1, c0 of a convex MATPOWER real-power cost row."""
    if len(row) < 5 or row[0] != 2 or row[3] not in (1, 2, 3) or len(row) < 4 + row[3]:
        raise ValueError('This helper requires model-2 costs of degree at most two')
    n = int(row[3])
    coeffs = [0.] * (3 - n) + list(row[4:4 + n])
    if not all(map(math.isfinite, coeffs)) or coeffs[0] < 0:
        raise ValueError('Expected finite coefficients and a nonnegative quadratic term')
    return coeffs


def difference_report(base, cf, target_loading):
    cost_key = 'total_cost_dollars_per_hour'
    price_key = 'lmp_dollars_per_MWh'
    base_prices = {r['bus']: r[price_key] for r in base['lmp_by_bus']}
    cf_prices = {r['bus']: r[price_key] for r in cf['lmp_by_bus']}
    changes = [(round(cf_prices[bus] - lmp, 6), bus) for bus, lmp in base_prices.items()]
    drops = sorted(change for change in changes if change[0] < 0)[:3]
    reduction = round(base[cost_key] - cf[cost_key], 6)
    if reduction < -1e-4:
        raise RuntimeError('An increase in a single limit raised cost: check both solves')
    return {'base_case': base, 'counterfactual': cf, 'impact_analysis': {
        'cost_reduction_dollars_per_hour': max(0.0, reduction),
        'buses_with_largest_lmp_drop': [
            {'bus': bus, 'base_lmp': base_prices[bus], 'cf_lmp': cf_prices[bus], 'delta': delta}
            for delta, bus in drops],
        'congestion_relieved': bool(target_loading < NEAR_LIMIT)}}


def clear_market(data, endpoints, increase_pct, model='reactance-only'):
    import cvxpy as cp
    import numpy as np
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import connected_components

    base_mva = float(data['baseMVA'])
    if not math.isfinite(base_mva) or base_mva <= 0:
        raise ValueError('baseMVA must be positive and finite')
    if not math.isfinite(increase_pct) or increase_pct <= 0:
        raise ValueError('Increase must be a positive percentage, e.g. 20')

    bus = np.asarray(data['bus'], dtype=float)
    gen = np.asarray(data['gen'], dtype=float)
    branch = np.asarray(data['branch'], dtype=float)
    if np.any(bus[:, 1] == 4):
        raise ValueError('Isolated type-4 buses require an explicit convention for undefined LMPs')
    target = target_index(branch, endpoints)
    A, H, shift_pu, index = build_dc_matrices(branch, bus, model)
    online = np.flatnonzero(gen[:, 7] > 0)
    if not len(online):
        raise ValueError('No in-service generators')
    cost_rows = data['gencost']
    if len(cost_rows) not in (len(gen), 2 * len(gen)):
        raise ValueError('gencost must have one real-power cost row per generator')
    c2, c1, c0 = np.asarray([polynomial_coefficients(cost_rows[i]) for i in online]).T
    cap = np.asarray(data['reserve_capacity'], dtype=float)
    req = float(data['reserve_requirement'])
    if cap.shape != (len(gen),) or np.any(cap < 0) or not np.all(np.isfinite(cap)):
        raise ValueError('reserve_capacity must give a nonnegative MW value per generator row')
    if not math.isfinite(req) or req < 0:
        raise ValueError('reserve_requirement must be a nonnegative MW value')
    cap = cap[online]
    pmax, pmin = gen[online, 8], gen[online, 9]
    if not np.all(np.isfinite([pmin, pmax])) or np.any(pmin > pmax):
        raise ValueError('In-service generators require finite and ordered PMIN/PMAX')
    gbus = np.array([index[int(i)] for i in gen[online, 0]])
    G = csr_matrix((np.ones(len(online)), (gbus, np.arange(len(online)))),
                   shape=(len(bus), len(online)))

    in_service = branch[:, 10] > 0
    service_ratings = branch[in_service, 5]
    if not np.all(np.isfinite(service_ratings)) or np.any(service_ratings < 0):
        raise ValueError('In-service branch RATE_A must be finite and nonnegative')
    local_A = A[in_service]
    n_islands, labels = connected_components(local_A.T @ local_A, directed=False)
    refs = []
    for k in range(n_islands):
        island = np.flatnonzero(labels == k)
        ref = island[bus[island, 1] == 3]
        refs.append(ref[0] if ref.size else island[0])
    limited = np.flatnonzero(in_service & (branch[:, 5] > 0))
    rating = branch[limited, 5].copy()
    target_pos = int(np.flatnonzero(limited == target)[0])
    demand = bus[:, 2] + (bus[:, 4] if model == 'matpower' else 0.)

    theta = cp.Variable(len(bus))
    pg = cp.Variable(len(online))
    reserve = cp.Variable(len(online))
    limits = cp.Parameter(len(limited), nonneg=True)
    flow = base_mva * (H @ theta + shift_pu)
    # The dual multiplies demand with coefficient +1 in an MW equation.
    balance = (A.T @ flow + demand - G @ pg == 0)
    requirement = (req - cp.sum(reserve) <= 0)
    constraints = [theta[refs] == 0, balance, pg >= pmin, reserve >= 0,
                   reserve <= cap, pg + reserve <= pmax, requirement,
                   flow[limited] <= limits, -flow[limited] <= limits]
    angle_constraints = []
    if model == 'matpower':
        lo = np.flatnonzero(in_service & (branch[:, 11] > -360)
                            & np.any(branch[:, 11:13] != 0, axis=1))
        hi = np.flatnonzero(in_service & (branch[:, 12] < 360)
                            & np.any(branch[:, 11:13] != 0, axis=1))
        if lo.size:
            angle_constraints.append(A[lo] @ theta >= np.deg2rad(branch[lo, 11]))
        if hi.size:
            angle_constraints.append(A[hi] @ theta <= np.deg2rad(branch[hi, 12]))
    cost = c1 @ pg + c0.sum()
    quadratic = np.any(c2 > 0)
    if quadratic:
        cost += cp.sum(cp.multiply(c2, cp.square(pg)))
    problem = cp.Problem(cp.Minimize(cost), constraints + angle_constraints)

    f = np.array([index[int(i)] for i in branch[:, 0]])
    t = np.array([index[int(i)] for i in branch[:, 1]])
    b, shift = np.asarray([branch_parameters(br, model) for br in branch]).T

    def solve(rates):
        limits.value = rates
        if quadratic:
            problem.solve(solver=cp.CLARABEL, tol_gap_abs=1e-7, tol_gap_rel=1e-10,
                          tol_feas=1e-10)
        else:
            problem.solve(solver=cp.SCIPY, scipy_options={'method': 'highs'})
        if problem.status != cp.OPTIMAL:
            raise RuntimeError(f'Market status is {problem.status}; no report written')
        if balance.dual_value is None or requirement.dual_value is None:
            raise RuntimeError('Solver did not return required market prices')
        p, r, a = pg.value, reserve.value, theta.value
        lmps = np.asarray(balance.dual_value)
        mcp = float(requirement.dual_value)
        flows = (base_mva * b) * (a[f] - a[t] - shift)
        # Audit KCL using signed terminal flows, not the optimizer's nodal matrix.
        exports = (np.bincount(f, weights=flows, minlength=len(bus))
                   - np.bincount(t, weights=flows, minlength=len(bus)))
        generation = np.bincount(gbus, weights=p, minlength=len(bus))
        residual = max(0., np.max(abs(generation - demand - exports)),
                       np.max(abs(flows[limited]) - rates), np.max(pmin - p),
                       np.max(p + r - pmax), np.max(-r), np.max(r - cap),
                       req - r.sum())
        total_cost = float(np.sum((c2 * p + c1) * p + c0))
        if not all(np.isfinite(v).all() for v in (p, r, a, flows, lmps, mcp, total_cost)):
            raise RuntimeError('Nonfinite market solution')
        if (residual > 1e-4 or abs(p.sum() - demand.sum()) > 1e-4
                or any(np.max(con.violation()) > 1e-7 for con in angle_constraints)
                or not math.isclose(total_cost, problem.value, abs_tol=1e-6, rel_tol=1e-10)):
            raise RuntimeError(f'Failed ex-post feasibility/objective checks ({residual:g} MW)')
        loading = abs(flows[limited]) / rates
        result = {
            'total_cost_dollars_per_hour': round(total_cost, 6),
            'lmp_by_bus': [{'bus': int(bus[i, 0]), 'lmp_dollars_per_MWh': round(float(lmps[i]), 6)}
                           for i in range(len(bus))],
            'reserve_mcp_dollars_per_MWh': round(mcp, 6),
            'binding_lines': [
                {'from': int(branch[limited[i], 0]), 'to': int(branch[limited[i], 1]),
                 'flow_MW': round(float(flows[limited[i]]), 8),
                 'limit_MW': float(rates[i])}
                for i in np.flatnonzero(loading >= NEAR_LIMIT)]}
        print(f'Optimal: ${total_cost:,.6f}/h; max violation {residual:.3g} MW; '
              f'reserve {r.sum():.3f}/{req:.3f} MW; target '
              f'{flows[target]:.4f}/{rates[target_pos]:.4f} MW ({loading[target_pos]:.3%})',
              file=sys.stderr)
        return result, loading[target_pos]

    base, _ = solve(rating)
    cf_rating = rating.copy()
    cf_rating[target_pos] *= 1. + increase_pct / 100.
    cf, target_loading = solve(cf_rating)
    return difference_report(base, cf, target_loading)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('network', type=Path)
    cli.add_argument('--target', type=int, nargs=2, required=True, metavar=('FROM', 'TO'))
    cli.add_argument('--increase-pct', type=float, required=True)
    cli.add_argument('--model', choices=MODELS, default='reactance-only')
    cli.add_argument('--output', type=Path, default=Path('report.json'))
    args = cli.parse_args()
    if args.output.resolve() == args.network.resolve():
        cli.error('Output must not overwrite the network snapshot')
    with args.network.open() as file:
        data = json.load(file)
    print(f'{args.model}: {len(data["bus"])} buses, {len(data["gen"])} generators, '
          f'{len(data["branch"])} branches; no explicit reserve offers modeled', file=sys.stderr)
    report = clear_market(data, args.target, args.increase_pct, args.model)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')


if __name__ == '__main__':
    main()
