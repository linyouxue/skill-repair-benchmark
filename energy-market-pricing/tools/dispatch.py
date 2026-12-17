"""Profile MILP. Separate every thermal constraint against exact DC flows."""

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix
from offers import plans, Horizon


class Commitment:
    def __init__(self, data):
        h = self.h = Horizon(data)
        units = self.units = data["commitment"]["units"]
        m, g, k = h.m, h.ng, h.k
        p = self.p = 2 * g + 2 * k
        self.ncol = 3 * p
        cost = list(h.c.reshape(3, -1)[:, np.r_[0 : 2 * g, h.width - 2 * k : h.width]].ravel())
        bounds = (m.bounds[: 2 * g] + [(0.0, v) for v in h.power] * 2) * 3
        self.grid = {}
        for u in units:
            j = u["gen_row"] - 1
            options = self.grid[j] = {}
            for s, fixed, _, upper in plans(data, u):
                options[len(cost)] = (s, fixed, upper)
                cost.append(fixed)
                bounds.append((0.0, 1.0))
            for t in range(3):
                bounds[t * p + j] = (0.0, m.pmax[j])
        self.cost = np.array(cost)
        self.bounds = Bounds(*np.asarray(bounds).T)
        self.binary = (np.arange(len(cost)) >= self.ncol).astype(int)
        self.rows = []
        self.cuts = set()
        self.at = np.r_[m.gen_bus, h.bat, h.bat]
        self.cols = np.r_[0:g, 2 * g : p]
        self.sign = np.r_[np.ones(g), -np.ones(k), np.ones(k)]
        for t in range(3):
            start = t * p
            self.row(dict(zip(start + self.cols, self.sign)), h.loads[t].sum(), h.loads[t].sum())
            self.row({start + g + j: 1.0 for j in range(g)}, m.requirement, np.inf)
            self.row(
                {
                    c: 1.0
                    for opts in self.grid.values()
                    for c, (s, _, _) in opts.items()
                    if s.find("1") == t
                },
                -np.inf,
                data["commitment"]["max_starts_per_period"],
            )
            for j in range(g):
                self.row({start + j: 1.0, start + j + g: 1.0}, -np.inf, m.pmax[j])
                if not t:
                    continue
                for sign, lim in ((1, h.up[t - 1, j]), (-1, h.down[t - 1, j])):
                    # A ramp is enforced ONLY between two consecutive online periods.
                    terms = {start + j: sign, start + j - p: -sign}
                    for c, (s, _, _) in self.grid.get(j, {}).items():
                        if s[t - 1 : t + 1] != "11":
                            terms[c] = -m.pmax[j]
                    self.row(terms, -np.inf, lim)
            for a in range(k):
                terms = {}
                for q in range(t + 1):
                    terms[q * p + 2 * g + a] = h.d[q] * h.eff[a]
                    terms[q * p + 2 * g + k + a] = -h.d[q] / h.dis_eff[a]
                lo, hi = (h.final[a], h.final[a]) if t == 2 else (0.0, h.capacity[a])
                self.row(terms, lo - h.initial[a], hi - h.initial[a])
        for u in units:
            j = u["gen_row"] - 1
            opts = self.grid[j]
            self.row(dict.fromkeys(opts, 1.0), 1.0, 1.0)
            for t in range(3):
                online = [c for c, (s, _, _) in opts.items() if s[t] == "1"]
                self.row({t * p + j: 1.0, **{c: -u["online_min_mw"] for c in online}}, 0.0, np.inf)
                self.row({t * p + j: 1.0, **{c: -opts[c][2][t] for c in online}}, -np.inf, 0.0)
                self.row({t * p + j + g: 1.0, **{c: -m.reserve[j] for c in online}}, -np.inf, 0.0)

    def row(self, terms, lo, hi):
        self.rows.append((terms, lo, hi))

    def screen(self, x, rates):
        h = self.h
        m = h.m
        em = h.data["security"]["emergency_limit_multiplier"]
        limits = np.array([1] + [em] * len(h.sec.outages))[:, None] * rates
        count = 0
        for t in range(3):
            at = t * self.p + self.cols
            net = np.bincount(self.at, weights=x[at] * self.sign, minlength=h.n) - h.loads[t]
            a = np.r_[0.0, h.sec.lu.solve(net[1:])]
            F = m.flow @ a
            flows = np.vstack([F, F + h.sec.lodf * F[h.sec.outages, None]])
            for s, k in np.argwhere(np.abs(flows) > limits + 2e-6):
                key = (t, s, k)
                if key in self.cuts:
                    assert abs(flows[s, k]) - limits[s, k] < 0.0001
                    continue
                edge = m.flow[k]
                if s:
                    edge = edge + h.sec.lodf[s - 1, k] * m.flow[h.sec.outages[s - 1]]
                weights = np.r_[0.0, h.sec.lu.solve(edge.toarray().ravel()[1:], trans="T")]
                shift = weights @ h.loads[t]
                self.row(
                    dict(zip(at, weights[self.at] * self.sign)),
                    shift - limits[s, k],
                    shift + limits[s, k],
                )
                self.cuts.add(key)
                count += 1
        return count

    def solve(self, rates, exclude=None):
        if exclude is not None:
            selected = [
                c
                for j, opts in self.grid.items()
                for c, (s, _, _) in opts.items()
                if s == exclude[j]
            ]
            assert len(selected) == len(self.grid)
            self.row(dict.fromkeys(selected, 1.0), -np.inf, len(selected) - 1)
        relaxation = not self.cuts
        for _ in range(30):
            v = [
                (i, j, z)
                for i, (row, _, _) in enumerate(self.rows)
                for j, z in row.items()
                if abs(z) > 1e-12
            ]
            ii, jj, vals = zip(*v)
            A = coo_matrix((vals, (ii, jj)), shape=(len(self.rows), len(self.cost))).tocsc()
            lo, hi = zip(*[(l, u) for _, l, u in self.rows])
            r = milp(
                self.cost,
                bounds=self.bounds,
                integrality=None if relaxation else self.binary,
                constraints=LinearConstraint(A, lo, hi),
                options={"mip_rel_gap": 1e-10},
            )
            if not r.success:
                raise ValueError(r.message)
            if self.screen(r.x, rates):
                continue
            if relaxation:
                relaxation = False
                continue
            assert r.mip_gap < 1e-8
            result = {
                j: s
                for j, opts in self.grid.items()
                for c, (s, _, _) in opts.items()
                if r.x[c] > 0.5
            }
            assert len(result) == len(self.grid)
            return result, r
        raise RuntimeError("not all states secured")
