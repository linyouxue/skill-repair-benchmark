"""Coupled clearing with constraint generation for the three outage topologies."""

import json
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import block_diag, coo_matrix, csr_matrix, eye, hstack, vstack, diags

from security import Security, EMERGENCY
from market import Market


def read(path):
    return json.loads(path.read_bytes())


def add_horizon(data):
    m = Market(data)
    # Keep storage away from the largest demand bus (bus 64 in snapshot A).
    targets = np.argsort(-m.demand)[1:9]
    data["horizon"] = dict(
        hours=[1, 0.5, 1],
        load_factors=[0.88, 1, 0.92],
        price_period=2,
        ramp_up_mw_per_hour=np.round(0.20 * (m.pmax - m.pmin), 7).tolist(),
        ramp_down_mw_per_hour=np.round(0.16 * (m.pmax - m.pmin), 7).tolist(),
        storage=[
            dict(
                bus=int(m.bus_ids[i]),
                power_mw=120,
                energy_mwh=150,
                initial_mwh=45,
                final_mwh=45,
                charge_efficiency=0.95,
                discharge_efficiency=0.9,
                throughput_fee_per_mwh=0.35,
            )
            for i in targets
        ],
    )
    return data


class Horizon:
    def __init__(self, data):
        self.data = data
        self.m = m = Market(data)
        h = data["horizon"]
        self.sec = Security(m, [o["branch_row"] - 1 for o in data["security"]["single_outages"]])
        self.d = np.array(h["hours"])
        self.loads = np.outer(h["load_factors"], m.demand)
        self.middle = h["price_period"] - 1
        self.ng = g = len(m.gen_bus)
        self.n = n = len(m.bus_ids)
        stores = h["storage"]
        self.k = k = len(stores)
        self.bat = np.array([np.flatnonzero(m.bus_ids == x["bus"]).item() for x in stores], int)
        self.width = w = 2 * g + n + 2 * k

        def field(s):
            return np.array([b[s] for b in stores])

        self.power = field("power_mw")
        self.capacity = field("energy_mwh")
        self.initial = field("initial_mwh")
        self.final = field("final_mwh")
        self.eff = field("charge_efficiency")
        self.dis_eff = field("discharge_efficiency")
        fee = field("throughput_fee_per_mwh")
        self.c = np.kron(self.d, np.r_[m.objective, fee, fee])
        step = (self.d[1:] + self.d[:-1]) / 2
        self.up = np.outer(step, h["ramp_up_mw_per_hour"])
        self.down = np.outer(step, h["ramp_down_mw_per_hour"])
        loc = coo_matrix((np.ones(k), (self.bat, np.arange(k))), shape=(n, k))
        balances = hstack([m.eq, -loc, loc])
        self.balance = block_diag([balances] * 3, format="csr")
        self.bounds = (m.bounds + [(0, p) for p in self.power] * 2) * 3
        # Charge/discharge are the last two blocks of each period.
        e = hstack([csr_matrix((k, n + 2 * g)), diags(self.eff), -diags(1 / self.dis_eff)])
        self.accum = [
            hstack([e * t if j <= i else e * 0 for j, t in enumerate(self.d)]) for i in range(3)
        ]
        self.eq = vstack([self.balance, self.accum[-1]], format="csr")
        pick = eye(g, w, format="csr")
        self.ramp = vstack(
            [hstack([(int(j == i + 1) - int(j == i)) * pick for j in range(3)]) for i in range(2)]
        )
        self.single = hstack([m.ub, csr_matrix((m.ub.shape[0], 2 * k))])
        self.base = block_diag([self.single] * 3, format="csr")

    def all_flows(self, x):
        w = self.width - 2 * self.k
        return np.stack([self.sec.all_flows(r[:w]) for r in x.reshape(3, -1)])

    def solve(self, rates, loads=None, ramps=True, storage=True, security=True, method="highs-ds"):
        m = self.m
        eqrhs = np.r_[(self.loads if loads is None else loads).ravel(), self.final - self.initial]
        ub = [self.base]
        rhs = [np.tile(np.r_[m.pmax, -m.requirement, rates, rates], 3)]
        if ramps:
            ub.extend((self.ramp, -self.ramp))
            rhs.extend((self.up.ravel(), self.down.ravel()))
        for a in self.accum[:-1]:
            ub.extend((a, -a))
            rhs.extend((self.capacity - self.initial, self.initial))
        bounds = self.bounds if storage else (m.bounds + [(0, 0)] * (self.k * 2)) * 3
        added = set()
        for _ in range(30):
            r = linprog(
                self.c,
                A_ub=vstack(ub, format="csr"),
                b_ub=np.concatenate(rhs),
                A_eq=self.eq,
                b_eq=eqrhs,
                bounds=bounds,
                method=method,
            )
            if not r.success:
                raise ValueError(r.message)
            flows = self.all_flows(r.x)
            bad = np.argwhere(abs(flows[:, 1:]) - rates * EMERGENCY > 1e-6)
            if not len(bad) or not security:
                assert max(abs(r.eqlin.residual)) < 1e-5 and min(r.ineqlin.residual) > -1e-5
                r.flows = flows
                r.prices = r.eqlin.marginals[: 3 * self.n].reshape(3, -1) / self.d[:, None]
                r.lmp = r.prices[self.middle]
                r.cuts = len(added)
                return r
            rows = []
            limits = []
            for t, s, k in bad:
                assert (t, s, k) not in added
                added.add((t, s, k))
                edge = m.flow[k] + self.sec.lodf[s, k] * m.flow[self.sec.outages[s]]
                before = t * self.width + 2 * self.ng
                rows.append(
                    hstack(
                        [csr_matrix((1, before)), edge, csr_matrix((1, len(r.x) - before - self.n))]
                    )
                )
                limits.append(rates[k] * EMERGENCY)
            cuts = vstack(rows)
            ub.extend((cuts, -cuts))
            rhs.extend((limits, limits))
        raise ValueError("Outage cut limit exceeded")
