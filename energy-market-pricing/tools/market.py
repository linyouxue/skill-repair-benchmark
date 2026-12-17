"""MW-form implementation of the pinned SkillsBench primal DC-OPF."""

import numpy as np
from scipy.sparse import bmat, coo_matrix, csr_matrix, diags, eye, hstack


class Market:
    def __init__(self, data):
        bus, gen, line, costs = (
            np.asarray(data[key]) for key in ("bus", "gen", "branch", "gencost")
        )
        self.bus_ids = bus[:, 0].astype(int)
        self.demand = bus[:, 2]
        index = {v: i for i, v in enumerate(self.bus_ids)}
        self.endpoints = line[:, :2].astype(int)
        self.ends = np.array([[index[a], index[b]] for a, b in self.endpoints])
        self.gen_bus = np.array([index[v] for v in gen[:, 0]])
        self.rates = line[:, 5].copy()
        self.x = line[:, 3]
        self.pmin, self.pmax = gen[:, 9], gen[:, 8]
        self.reserve = np.asarray(data["reserve_capacity"])
        self.requirement = data["reserve_requirement"]
        self.cost = costs[:, 5]
        self.base_mva = data["baseMVA"]
        n, m, k = len(bus), len(gen), len(line)
        if not (
            len(index) == n
            and (self.x > 0).all()
            and (self.rates > 0).all()
            and np.all(costs[:, 4] == 0)
            and np.all(costs[:, 6] == 0)
            and sum(bus[:, 1] == 3) == 1
        ):
            raise ValueError("Unexpected benchmark network or cost model")
        self.inc = coo_matrix(
            (np.tile([1.0, -1.0], k), (np.repeat(np.arange(k), 2), self.ends.ravel())), shape=(k, n)
        ).tocsr()
        self.flow = diags(self.base_mva / self.x) @ self.inc
        self.lap = self.inc.T @ self.flow
        unit = coo_matrix((np.ones(m), (self.gen_bus, np.arange(m))), shape=(n, m))
        z = csr_matrix
        self.eq = hstack([unit, z((n, m)), -self.lap], format="csr")
        self.ub = bmat(
            [
                [eye(m), eye(m), z((m, n))],
                [z((1, m)), -np.ones((1, m)), z((1, n))],
                [z((k, m)), z((k, m)), self.flow],
                [z((k, m)), z((k, m)), -self.flow],
            ],
            format="csr",
        )
        self.bounds = (
            list(zip(self.pmin, self.pmax))
            + [(0, r) for r in self.reserve]
            + [(0, 0) if v == 3 else (None, None) for v in bus[:, 1]]
        )
        self.objective = np.r_[self.cost, np.zeros(m + n)]

    def line_index(self, endpoints):
        matches = np.flatnonzero(
            np.all(np.sort(self.endpoints, axis=1) == sorted(endpoints), axis=1)
        )
        if len(matches) != 1:
            raise ValueError(f"Expected exactly one line between {endpoints}")
        return matches[0]
