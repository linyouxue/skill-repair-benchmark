"""Second implementation using explicit state angles, energy stocks and all limits."""

import numpy as np
from scipy.sparse import diags, coo_matrix, hstack, vstack, block_diag, csr_matrix, eye
from scipy.optimize import linprog
from scipy.sparse.csgraph import connected_components


def explicit(data, target, expansion, chosen):
    buses, units, lines, offers = [np.asarray(data[k]) for k in ("bus", "gen", "branch", "gencost")]
    h = data["horizon"]
    d = h["hours"]
    stores = h["storage"]
    loc = {int(bus[0]): i for i, bus in enumerate(buses)}
    n, g, k = len(loc), len(units), len(stores)
    outage = [None] + [x["branch_row"] - 1 for x in data["security"]["single_outages"]]
    top = len(outage)
    rates = lines[:, 5].copy()
    target_ix = [i for i, row in enumerate(lines) if set(row[:2]) == set(target)]
    assert len(target_ix) == 1
    rates[target_ix[0]] *= expansion
    angle = []
    laws = []
    limits = []
    for drop in outage:
        keep = np.ones(len(lines), bool)
        if drop is not None:
            keep[drop] = False
        a, b = zip(*[(loc[int(u)], loc[int(v)]) for u, v in lines[keep, :2]])
        j = len(a)
        inc = coo_matrix(
            (np.r_[np.ones(j), -np.ones(j)], (np.tile(np.arange(j), 2), np.r_[a, b])), shape=(j, n)
        ).tocsr()
        assert connected_components(inc.T @ inc, directed=False, return_labels=False) == 1
        line_map = diags(1e-4 * data["baseMVA"] / lines[keep, 3]) @ inc
        angle.append(-inc.T @ line_map)
        laws.append(line_map)
        limits.extend(
            rates[keep] * (1 if drop is None else data["security"]["emergency_limit_multiplier"])
        )
    gens = coo_matrix((np.ones(g), ([loc[int(v)] for v in units[:, 0]], range(g))), shape=(n, g))
    battery = coo_matrix((np.ones(k), ([loc[x["bus"]] for x in stores], range(k))), shape=(n, k))
    # Columns per period are generation, reserve, charge, discharge, closing stock and all state angles.
    pre = 2 * g + 3 * k
    w = pre + n * top
    common = hstack([gens, csr_matrix((n, g)), -battery, battery, csr_matrix((n, k))])
    eq = block_diag([hstack([vstack([common] * top), block_diag(angle)])] * 3, format="csr")
    demand = np.concatenate([np.tile(buses[:, 2] * m, top) for m in h["load_factors"]])
    # Aggregate injection is already zero in the intact state. Each outage
    # has the same injection, so its reference-bus balance is redundant.
    keep_balance = np.ones((3, top, n), bool)
    keep_balance[:, 1:, np.flatnonzero(buses[:, 1] == 3).item()] = False
    eq = eq[keep_balance.ravel()]
    demand = demand[keep_balance.ravel()]
    f = block_diag(laws)
    line_ub = hstack([csr_matrix((f.shape[0], pre)), f])
    head = hstack([eye(g), eye(g), csr_matrix((g, w - 2 * g))])
    reserve = csr_matrix((-np.ones(g), (np.zeros(g, dtype=int), np.arange(g, 2 * g))), shape=(1, w))
    single = vstack([line_ub, -line_ub, head, reserve])
    ub = block_diag([single] * 3)
    rhs = np.tile(np.r_[limits, limits, units[:, 8], -data["reserve_requirement"]], 3)

    def sparse(rows):
        triples = [(i, col, x) for i, (row, b) in enumerate(rows) for col, x in row.items()]
        ii, jj, v = zip(*triples)
        return coo_matrix((v, (ii, jj)), shape=(len(rows), 3 * w)), np.array([b for _, b in rows])

    bounds = []
    cost = []
    energy = []
    ramps = []
    # Rebuild pricing offers without calling the profile generator.
    profile = {}
    constants = 0.0
    starts = [0] * 3
    for info in data["commitment"]["units"]:
        ix = info["gen_row"] - 1
        on = np.array([int(v) for v in chosen[ix]])
        assert len(on) == 3 and on.sum() == chosen[ix].count("1")
        cap = units[ix, 8]
        mx = on * float(cap)
        mn = on * info["online_min_mw"]
        delta = 0.0
        if on.any():
            first, last = np.flatnonzero(on)[[0, -1]]
            starts[first] += 1
            assert on[first : last + 1].all()
            hours = on @ d
            assert hours >= info["minimum_run_hours"]
            mx[first] = min(mx[first], info["startup_max_mw"])
            if last < 2:
                mx[last] = min(mx[last], info["shutdown_max_mw"])
            off = info["initial_off_hours"] + sum(d[:first])
            start_cost = max(
                (h, f) for h, f in zip(info["delay_hours"], info["startup_usd"]) if h <= off
            )[1]
            if info["fast_start"]:
                mn *= 0
                delta = (start_cost / hours + info["no_load_usd_per_hour"]) / cap
            else:
                constants += start_cost + hours * info["no_load_usd_per_hour"]
        profile[ix] = (on, mn, mx, delta)
    assert max(starts) <= data["commitment"]["max_starts_per_period"]
    for t, dt in enumerate(d):
        bids = offers[:, 5].copy()
        for ix, (_, _, _, delta) in profile.items():
            bids[ix] += delta
        cost.extend(
            np.r_[
                bids,
                np.zeros(g),
                np.tile([b["throughput_fee_per_mwh"] for b in stores], 2),
                np.zeros(k + top * n),
            ]
            * dt
        )
        bounds += list(zip(units[:, 9], units[:, 8])) + [
            (0, cap) for cap in data["reserve_capacity"]
        ]
        for ix, (on, mn, mx, _) in profile.items():
            bounds[t * w + ix] = (mn[t], mx[t])
            if not on[t]:
                bounds[t * w + g + ix] = (0.0, 0.0)
        bounds += [(0, b["power_mw"]) for b in stores] * 2
        bounds += [
            (0, b["energy_mwh"]) if t < 2 else (b["final_mwh"], b["final_mwh"]) for b in stores
        ]
        bounds += [(0, 0) if a == 3 else (None, None) for a in buses[:, 1]] * top
        for i, b in enumerate(stores):
            pos = t * w + 2 * g + i
            terms = {
                pos: -dt * b["charge_efficiency"],
                pos + k: dt / b["discharge_efficiency"],
                pos + 2 * k: 1,
            }
            if t:
                terms[pos + 2 * k - w] = -1
            energy.append((terms, 0 if t else b["initial_mwh"]))
        if t:
            dist = (dt + d[t - 1]) / 2
            for i in range(g):
                if i in profile and not profile[i][0][t - 1 : t + 1].all():
                    continue
                p = t * w + i
                ramps.append(({p: 1, p - w: -1}, dist * h["ramp_up_mw_per_hour"][i]))
                ramps.append(({p: -1, p - w: 1}, dist * h["ramp_down_mw_per_hour"][i]))
    stocks, e = sparse(energy)
    ramp, r = sparse(ramps)
    # Accept only an optimal point agreeing with the other formulation.
    kwargs = dict(
        A_eq=vstack([eq, stocks], format="csr"),
        b_eq=np.r_[demand, e],
        A_ub=vstack([ub, ramp], format="csr"),
        b_ub=np.r_[rhs, r],
        bounds=bounds,
    )
    for method in ("highs-ipm", "highs-ds"):
        sol = linprog(cost, method=method, **kwargs)
        if sol.success:
            break
    if not sol.success:
        raise ValueError(sol.message)
    assert max(abs(sol.eqlin.residual)) < 1e-5 and min(sol.ineqlin.residual) > -1e-5
    dual = np.zeros((3, top, n))
    dual[keep_balance] = sol.eqlin.marginals[: len(demand)]
    prices = dual.sum(axis=1)
    return sol.fun + constants, prices / np.asarray(d)[:, None], method
