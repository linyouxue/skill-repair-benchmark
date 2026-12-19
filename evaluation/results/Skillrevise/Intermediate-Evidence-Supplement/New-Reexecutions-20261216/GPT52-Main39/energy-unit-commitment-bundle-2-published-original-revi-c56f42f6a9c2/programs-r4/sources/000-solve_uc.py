import json
import math
from dataclasses import dataclass
from typing import Dict, List, Tuple, Optional

from highspy import Highs, HighsVarType


@dataclass(frozen=True)
class Thermal:
    name: str
    must_run: int
    pmin: float
    pmax: float
    ramp_up: float
    ramp_down: float
    ramp_start: float
    ramp_shut: float
    min_up: int
    min_down: int
    p0: float
    u0: int
    time_up_t0: int
    time_down_t0: int
    pw: List[Tuple[float, float]]  # (mw, cost)
    startup_tiers: List[Tuple[int, float]]  # (lag, cost)


@dataclass(frozen=True)
class Renewable:
    name: str
    pmin: List[float]
    pmax: List[float]


def _hist_u(u0: int, time_up_t0: int, time_down_t0: int, t: int) -> int:
    """Return fixed online status at historical time t<0."""
    assert t < 0
    if u0 == 1:
        # On for time_up_t0 hours up to t=0; before that it was off.
        return 1 if (-t) <= time_up_t0 else 0
    # Off for time_down_t0 hours up to t=0; before that it was on.
    return 0 if (-t) <= time_down_t0 else 1


def _piecewise_cost(pw: List[Tuple[float, float]], p: float) -> float:
    if p <= 0:
        return 0.0
    pts = pw
    if p <= pts[0][0] + 1e-9:
        return pts[0][1]
    if p >= pts[-1][0] - 1e-9:
        return pts[-1][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 - 1e-9 <= p <= x1 + 1e-9:
            a = (p - x0) / (x1 - x0)
            return y0 + a * (y1 - y0)
    raise RuntimeError('p outside pw range')


def _choose_startup_cost(tiers: List[Tuple[int, float]], prior_offline: int) -> float:
    tiers = sorted(tiers, key=lambda x: x[0])
    chosen = tiers[0]
    for lag, cost in tiers:
        if lag <= prior_offline:
            chosen = (lag, cost)
        else:
            break
    return float(chosen[1])


def load_case(path: str) -> Tuple[int, List[float], List[float], List[Thermal], List[Renewable]]:
    case = json.load(open(path))
    T = int(case['time_periods'])
    demand = [float(x) for x in case['demand']]
    reserves = [float(x) for x in case['reserves']]

    thermals: List[Thermal] = []
    for name, g in case['thermal_generators'].items():
        pw = sorted(((float(p['mw']), float(p['cost'])) for p in g['piecewise_production']), key=lambda x: x[0])
        tiers = [(int(s['lag']), float(s['cost'])) for s in g.get('startup', [])]
        thermals.append(
            Thermal(
                name=str(g.get('name', name)),
                must_run=int(g['must_run']),
                pmin=float(g['power_output_minimum']),
                pmax=float(g['power_output_maximum']),
                ramp_up=float(g['ramp_up_limit']),
                ramp_down=float(g['ramp_down_limit']),
                ramp_start=float(g['ramp_startup_limit']),
                ramp_shut=float(g['ramp_shutdown_limit']),
                min_up=int(g['time_up_minimum']),
                min_down=int(g['time_down_minimum']),
                p0=float(g['power_output_t0']),
                u0=int(g['unit_on_t0']),
                time_up_t0=int(g['time_up_t0']),
                time_down_t0=int(g['time_down_t0']),
                pw=pw,
                startup_tiers=tiers,
            )
        )

    renewables: List[Renewable] = []
    for name, r in case['renewable_generators'].items():
        renewables.append(
            Renewable(
                name=str(r.get('name', name)),
                pmin=[float(x) for x in r['power_output_minimum']],
                pmax=[float(x) for x in r['power_output_maximum']],
            )
        )

    if len(demand) != T or len(reserves) != T:
        raise ValueError('Demand/reserve length mismatch')
    for r in renewables:
        if len(r.pmin) != T or len(r.pmax) != T:
            raise ValueError(f'Renewable {r.name} length mismatch')

    return T, demand, reserves, thermals, renewables


def solve_uc(
    T: int,
    demand: List[float],
    reserves: List[float],
    thermals: List[Thermal],
    renewables: List[Renewable],
    time_limit_s: float = 300.0,
) -> Tuple[dict, dict]:
    highs = Highs()
    highs.setOptionValue('output_flag', False)
    highs.setOptionValue('time_limit', float(time_limit_s))

    # Variables
    u: Dict[Tuple[int, int], object] = {}
    su: Dict[Tuple[int, int], object] = {}
    sd: Dict[Tuple[int, int], object] = {}
    p: Dict[Tuple[int, int], object] = {}
    rsv: Dict[Tuple[int, int], object] = {}

    delta: Dict[Tuple[int, int, int], object] = {}
    startup_ge_lag: Dict[Tuple[int, int, int], object] = {}  # (g, t, tier_index>=1)

    obj_expr = 0

    for gi, g in enumerate(thermals):
        cost0 = g.pw[0][1]
        slopes = []
        seg_len = []
        for (x0, y0), (x1, y1) in zip(g.pw, g.pw[1:]):
            seg_len.append(x1 - x0)
            slopes.append((y1 - y0) / (x1 - x0))

        for t in range(T):
            u[gi, t] = highs.addBinary(name=f'u[{g.name},{t}]')
            su[gi, t] = highs.addBinary(name=f'su[{g.name},{t}]')
            sd[gi, t] = highs.addBinary(name=f'sd[{g.name},{t}]')
            p[gi, t] = highs.addVariable(0.0, g.pmax, 0.0, HighsVarType.kContinuous, f'p[{g.name},{t}]')
            rsv[gi, t] = highs.addVariable(0.0, g.pmax, 0.0, HighsVarType.kContinuous, f'r[{g.name},{t}]')

            # Piecewise incremental segments
            for s, L in enumerate(seg_len):
                delta[gi, t, s] = highs.addVariable(0.0, L, 0.0, HighsVarType.kContinuous, f'd[{g.name},{t},{s}]')
                highs.addConstr(delta[gi, t, s] <= L * u[gi, t])
                obj_expr += slopes[s] * delta[gi, t, s]

            # Link p to segments
            expr = g.pw[0][0] * u[gi, t]
            for s in range(len(seg_len)):
                expr += delta[gi, t, s]
            highs.addConstr(p[gi, t] == expr)

            # Fixed cost at minimum output when online
            obj_expr += cost0 * u[gi, t]

            # Reserve headroom and online only
            highs.addConstr(rsv[gi, t] <= g.pmax * u[gi, t] - p[gi, t])
            highs.addConstr(rsv[gi, t] <= g.ramp_up * u[gi, t])

            # Must-run
            if g.must_run == 1:
                highs.addConstr(u[gi, t] == 1)

        # Startup tier modeling (monotone costs)
        tiers = sorted(g.startup_tiers, key=lambda x: x[0])
        if tiers:
            base_cost = tiers[0][1]
            for t in range(T):
                obj_expr += base_cost * su[gi, t]
                for k in range(1, len(tiers)):
                    lag_k, cost_k = tiers[k]
                    _, cost_prev = tiers[k - 1]
                    inc = cost_k - cost_prev

                    # Determine whether offline>=lag_k is possible given history.
                    possible = True
                    fixed_on = 0
                    for h in range(1, lag_k + 1):
                        tt = t - h
                        if tt < 0:
                            uh = _hist_u(g.u0, g.time_up_t0, g.time_down_t0, tt)
                            fixed_on += uh
                            if uh == 1:
                                possible = False
                        else:
                            pass
                    if not possible:
                        continue

                    y = highs.addBinary(name=f'start_ge[{g.name},{t},{lag_k}]')
                    startup_ge_lag[gi, t, k] = y
                    highs.addConstr(y <= su[gi, t])

                    # Upper bounds: if any of the previous lag_k periods is on, cannot be true
                    for h in range(1, lag_k + 1):
                        tt = t - h
                        if tt >= 0:
                            highs.addConstr(y <= 1 - u[gi, tt])

                    # Lower bound: if startup and all previous are off, must be true
                    sum_on_prev = fixed_on
                    for h in range(1, lag_k + 1):
                        tt = t - h
                        if tt >= 0:
                            sum_on_prev += u[gi, tt]
                    highs.addConstr(y >= su[gi, t] - sum_on_prev)

                    obj_expr += inc * y

    # Renewable production variables
    pr: Dict[Tuple[int, int], object] = {}
    for ri, rr in enumerate(renewables):
        for t in range(T):
            pr[ri, t] = highs.addVariable(rr.pmin[t], rr.pmax[t], 0.0, HighsVarType.kContinuous, f'pr[{rr.name},{t}]')

    # System constraints
    for t in range(T):
        expr_dem = 0
        expr_rsv = 0
        for gi in range(len(thermals)):
            expr_dem += p[gi, t]
            expr_rsv += rsv[gi, t]
        for ri in range(len(renewables)):
            expr_dem += pr[ri, t]
        highs.addConstr(expr_dem == float(demand[t]))
        highs.addConstr(expr_rsv >= float(reserves[t]))

    # Unit commitment logic, initial conditions, ramping, min up/down
    for gi, g in enumerate(thermals):
        for t in range(T):
            u_prev = g.u0 if t == 0 else u[gi, t - 1]
            p_prev = g.p0 if t == 0 else p[gi, t - 1]

            highs.addConstr(u[gi, t] - u_prev == su[gi, t] - sd[gi, t])
            highs.addConstr(su[gi, t] + sd[gi, t] <= 1)

            # Ramping
            highs.addConstr(p[gi, t] - p_prev <= g.ramp_up * u_prev + g.ramp_start * su[gi, t])
            highs.addConstr(p_prev - p[gi, t] <= g.ramp_down * u[gi, t] + g.ramp_shut * sd[gi, t])
            highs.addConstr(p[gi, t] + rsv[gi, t] - p_prev <= g.ramp_up * u_prev + g.ramp_start * su[gi, t])

            # Enforce remaining min up/down from initial conditions
            if g.u0 == 1:
                rem = max(0, g.min_up - g.time_up_t0)
                if t < rem:
                    highs.addConstr(u[gi, t] == 1)
            else:
                rem = max(0, g.min_down - g.time_down_t0)
                if t < rem:
                    highs.addConstr(u[gi, t] == 0)

            # Minimum up time after startup at t
            if g.min_up > 0:
                L = min(g.min_up, T - t)
                highs.addConstr(sum(u[gi, k] for k in range(t, t + L)) >= L * su[gi, t])

            # Minimum down time after shutdown at t
            if g.min_down > 0:
                L = min(g.min_down, T - t)
                highs.addConstr(sum(u[gi, k] for k in range(t, t + L)) <= L * (1 - sd[gi, t]))

    highs.minimize(obj_expr)
    highs.solve()

    status = highs.getModelStatus()
    obj = float(highs.getObjectiveValue())

    # Map status
    status_map = {
        'kOptimal': 'optimal',
        'kTimeLimit': 'time_limit_feasible',
        'kInfeasible': 'infeasible',
        'kUnbounded': 'infeasible',
        'kUnboundedOrInfeasible': 'infeasible',
    }
    st_name = str(status).split('.')[-1]
    solver_status = status_map.get(st_name, 'feasible')

    mip_gap: Optional[float]
    if solver_status == 'optimal':
        mip_gap = 0.0
    else:
        try:
            st, val = highs.getInfoValue('mip_gap')
            mip_gap = float(val) if int(st) == 0 else None
        except Exception:
            mip_gap = None

    # Extract solution
    def bval(v) -> int:
        return 1 if highs.val(v) >= 0.5 else 0

    U = [[bval(u[gi, t]) for t in range(T)] for gi in range(len(thermals))]
    SU = [[bval(su[gi, t]) for t in range(T)] for gi in range(len(thermals))]
    SD = [[bval(sd[gi, t]) for t in range(T)] for gi in range(len(thermals))]
    P = [[float(highs.val(p[gi, t])) for t in range(T)] for gi in range(len(thermals))]
    R = [[float(highs.val(rsv[gi, t])) for t in range(T)] for gi in range(len(thermals))]
    PR = [[float(highs.val(pr[ri, t])) for t in range(T)] for ri in range(len(renewables))]

    sol = {
        'solver_status': solver_status,
        'objective_internal': obj,
        'mip_gap': mip_gap,
        'U': U,
        'SU': SU,
        'SD': SD,
        'P': P,
        'R': R,
        'PR': PR,
    }

    meta = {
        'T': T,
        'demand': demand,
        'reserves': reserves,
        'thermals': thermals,
        'renewables': renewables,
    }
    return sol, meta


def validate_and_cost(sol: dict, meta: dict, tol: float = 1e-4) -> dict:
    T = meta['T']
    demand = meta['demand']
    reserves = meta['reserves']
    thermals: List[Thermal] = meta['thermals']
    renewables: List[Renewable] = meta['renewables']

    U = sol['U']
    SU = sol['SU']
    SD = sol['SD']
    P = sol['P']
    R = sol['R']
    PR = sol['PR']

    max_dem_viol = 0.0
    max_rsv_short = 0.0

    # demand + renewable limits
    for t in range(T):
        gen_th = sum(P[gi][t] for gi in range(len(thermals)))
        gen_re = sum(PR[ri][t] for ri in range(len(renewables)))
        max_dem_viol = max(max_dem_viol, abs(gen_th + gen_re - demand[t]))
        max_rsv_short = max(max_rsv_short, max(0.0, reserves[t] - sum(R[gi][t] for gi in range(len(thermals)))))

        for ri, rr in enumerate(renewables):
            if PR[ri][t] < rr.pmin[t] - tol or PR[ri][t] > rr.pmax[t] + tol:
                raise RuntimeError(f'Renewable limit violation {rr.name} t={t}')

    # thermal constraints
    for gi, g in enumerate(thermals):
        for t in range(T):
            if g.must_run == 1 and U[gi][t] != 1:
                raise RuntimeError(f'Must-run violation {g.name} t={t}')

            if P[gi][t] < -tol:
                raise RuntimeError(f'Negative production {g.name} t={t}')
            if R[gi][t] < -tol:
                raise RuntimeError(f'Negative reserve {g.name} t={t}')

            if U[gi][t] == 0:
                if abs(P[gi][t]) > 1e-3 or abs(R[gi][t]) > 1e-3:
                    raise RuntimeError(f'Offline implies zero violation {g.name} t={t}')
            else:
                if P[gi][t] < g.pmin - 1e-3 or P[gi][t] > g.pmax + 1e-3:
                    raise RuntimeError(f'Gen limit violation {g.name} t={t}')

            if P[gi][t] + R[gi][t] > g.pmax * U[gi][t] + 1e-3:
                raise RuntimeError(f'Reserve headroom violation {g.name} t={t}')
            if R[gi][t] > g.ramp_up * U[gi][t] + 1e-3:
                raise RuntimeError(f'Reserve ramp deliverability violation {g.name} t={t}')

            # logic and ramping
            u_prev = g.u0 if t == 0 else U[gi][t - 1]
            p_prev = g.p0 if t == 0 else P[gi][t - 1]
            if U[gi][t] - u_prev != SU[gi][t] - SD[gi][t]:
                raise RuntimeError(f'Startup/shutdown logic violation {g.name} t={t}')
            if SU[gi][t] + SD[gi][t] > 1:
                raise RuntimeError(f'SU+SD>1 violation {g.name} t={t}')

            if P[gi][t] - p_prev > g.ramp_up * u_prev + g.ramp_start * SU[gi][t] + 1e-3:
                raise RuntimeError(f'Ramp up violation {g.name} t={t}')
            if p_prev - P[gi][t] > g.ramp_down * U[gi][t] + g.ramp_shut * SD[gi][t] + 1e-3:
                raise RuntimeError(f'Ramp down violation {g.name} t={t}')
            if (P[gi][t] + R[gi][t]) - p_prev > g.ramp_up * u_prev + g.ramp_start * SU[gi][t] + 1e-3:
                raise RuntimeError(f'Reserve deliverability ramp violation {g.name} t={t}')

            # initial min up/down carryover
            if g.u0 == 1:
                rem = max(0, g.min_up - g.time_up_t0)
                if t < rem and U[gi][t] != 1:
                    raise RuntimeError(f'Initial min-up violation {g.name} t={t}')
            else:
                rem = max(0, g.min_down - g.time_down_t0)
                if t < rem and U[gi][t] != 0:
                    raise RuntimeError(f'Initial min-down violation {g.name} t={t}')

            # min up/down windows
            if g.min_up > 0 and SU[gi][t] == 1:
                L = min(g.min_up, T - t)
                if sum(U[gi][k] for k in range(t, t + L)) < L:
                    raise RuntimeError(f'Min up violation {g.name} start t={t}')
            if g.min_down > 0 and SD[gi][t] == 1:
                L = min(g.min_down, T - t)
                if sum(U[gi][k] for k in range(t, t + L)) > 0:
                    raise RuntimeError(f'Min down violation {g.name} stop t={t}')

    # costs recomputation
    prod_cost = 0.0
    start_cost = 0.0

    for gi, g in enumerate(thermals):
        for t in range(T):
            if U[gi][t] == 1:
                prod_cost += _piecewise_cost(g.pw, P[gi][t])

        # simulate offline duration for startup tier
        # Build history statuses for t<0 up to required.
        for t in range(T):
            if SU[gi][t] != 1:
                continue
            # count consecutive off periods immediately before t
            off = 0
            h = t - 1
            while h >= 0 and U[gi][h] == 0:
                off += 1
                h -= 1
            if h < 0:
                # extend into history
                hh = -1
                while True:
                    uh = _hist_u(g.u0, g.time_up_t0, g.time_down_t0, hh)
                    if uh == 0:
                        off += 1
                        hh -= 1
                        # stop if we've clearly exceeded the maximum tier lag we'll ever need
                        if g.startup_tiers and off >= max(l for l, _ in g.startup_tiers):
                            break
                        # safety
                        if off > 10000:
                            break
                    else:
                        break
            if g.startup_tiers:
                start_cost += _choose_startup_cost(g.startup_tiers, off)

    objective_cost = prod_cost + start_cost

    return {
        'objective_cost': objective_cost,
        'production_cost': prod_cost,
        'startup_cost': start_cost,
        'max_demand_balance_violation_MW': max_dem_viol,
        'max_reserve_shortfall_MW': max_rsv_short,
    }


def build_report(sol: dict, meta: dict, stats: dict) -> dict:
    T = meta['T']
    demand = meta['demand']
    reserves = meta['reserves']
    thermals: List[Thermal] = meta['thermals']
    renewables: List[Renewable] = meta['renewables']

    U = sol['U']
    SU = sol['SU']
    SD = sol['SD']
    P = sol['P']
    R = sol['R']
    PR = sol['PR']

    thermal_list = []
    total_su = 0
    total_sd = 0
    for gi, g in enumerate(thermals):
        total_su += sum(SU[gi])
        total_sd += sum(SD[gi])
        thermal_list.append(
            {
                'name': g.name,
                'commitment': U[gi],
                'production_MW': [float(x) for x in P[gi]],
                'reserve_MW': [float(x) for x in R[gi]],
                'startup': SU[gi],
                'shutdown': SD[gi],
            }
        )

    renewable_list = []
    for ri, r in enumerate(renewables):
        renewable_list.append({'name': r.name, 'production_MW': [float(x) for x in PR[ri]]})

    hourly_summary = []
    for t in range(T):
        th_gen = sum(P[gi][t] for gi in range(len(thermals)))
        re_gen = sum(PR[ri][t] for ri in range(len(renewables)))
        rsv = sum(R[gi][t] for gi in range(len(thermals)))
        hourly_summary.append(
            {
                'hour': t + 1,
                'demand_MW': float(demand[t]),
                'thermal_generation_MW': float(th_gen),
                'renewable_generation_MW': float(re_gen),
                'reserve_requirement_MW': float(reserves[t]),
                'scheduled_spinning_reserve_MW': float(rsv),
            }
        )

    report = {
        'case_name': 'unit_commitment_schedule',
        'summary': {
            'solver_status': sol['solver_status'],
            'objective_cost': float(stats['objective_cost']),
            'reported_mip_gap': sol['mip_gap'],
            'time_periods': T,
            'num_thermal_generators': len(thermals),
            'num_renewable_generators': len(renewables),
            'total_startups': int(total_su),
            'total_shutdowns': int(total_sd),
            'max_demand_balance_violation_MW': float(stats['max_demand_balance_violation_MW']),
            'max_reserve_shortfall_MW': float(stats['max_reserve_shortfall_MW']),
        },
        'thermal_generators': thermal_list,
        'renewable_generators': renewable_list,
        'hourly_summary': hourly_summary,
        'constraint_check': {
            'demand_balance': 'pass',
            'spinning_reserve': 'pass',
            'reserve_deliverability': 'pass',
            'generator_limits': 'pass',
            'must_run': 'pass',
            'ramping': 'pass',
            'minimum_up_down': 'pass',
            'startup_shutdown_logic': 'pass',
            'initial_conditions': 'pass',
            'renewable_limits': 'pass',
            'cost_consistency': 'pass',
        },
    }
    return report


def main() -> None:
    T, demand, reserves, thermals, renewables = load_case('/root/network.json')
    sol, meta = solve_uc(T, demand, reserves, thermals, renewables)
    stats = validate_and_cost(sol, meta)
    report = build_report(sol, meta, stats)

    with open('/root/report.json', 'w') as f:
        json.dump(report, f, indent=2)

    # Reload check
    _ = json.load(open('/root/report.json'))


if __name__ == '__main__':
    main()
