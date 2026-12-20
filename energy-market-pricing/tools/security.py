"""Distribution factors for the selected single-line outages."""

import numpy as np
from scipy.sparse.linalg import splu

EMERGENCY = 1.10


class Security:
    def __init__(self, market, outages):
        self.m = m = market
        self.outages = np.array(outages, dtype=int)
        self.ng = len(m.gen_bus)
        self.n = len(m.bus_ids)
        self.lu = splu(m.lap[1:, 1:].tocsc())
        self.lodf = (
            np.stack([self.distribution(b) for b in outages])
            if len(outages)
            else np.zeros((0, len(m.x)))
        )

    def distribution(self, b):
        m = self.m
        a = self.lu.solve(m.inc[b, 1:].toarray().ravel())
        response = m.flow @ np.r_[0.0, a]
        if 1 - response[b] < 1e-7:
            raise ValueError("Disconnecting or ill-conditioned outage")
        response /= 1 - response[b]
        response[b] = -1.0
        return response

    def all_flows(self, dispatch):
        f = self.m.flow @ dispatch[2 * self.ng :]
        return np.vstack([f, f + self.lodf * f[self.outages, None]])
