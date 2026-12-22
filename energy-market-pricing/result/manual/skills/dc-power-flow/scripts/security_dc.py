"""Sparse DC security constraints for a common injection across connected states.

Inputs use MW, radians, x in per unit and one-based outage row numbers.
For a lossless connected graph baseMVA cancels in the MW-to-MW map.
"""
import numpy as np
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import splu


class SecurityDC:
    def __init__(self, bus, branch, outage_rows=(), emergency=1.0):
        bus, br = np.asarray(bus), np.asarray(branch)
        self.idx = {int(b): i for i, b in enumerate(bus[:, 0])}
        n, m = len(bus), len(br)
        self.n, self.m = n, m
        ref = np.flatnonzero(bus[:, 1] == 3)
        self.keep = np.arange(n) != (ref[0] if ref.size else 0)
        i = np.arange(m)
        f, t = ([self.idx[int(b)] for b in br[:, k]] for k in (0, 1))
        a = coo_matrix((np.r_[np.ones(m), -np.ones(m)],
                       (np.r_[i, i], np.r_[f, t])), shape=(m, n)).tocsr()[:, self.keep]
        self.states = []
        for number in [None, *outage_rows]:
            b = 1.0 / br[:, 3].astype(float)
            if number is not None:
                if not (1 <= number <= m):
                    raise ValueError("Expected one-based outage rows")
                b[int(number)-1] = 0.0
            flow = (diags(b) @ a).tocsr()
            lu = splu((a.T @ flow).tocsc())
            self.states.append((flow, lu, 1.0 if number is None else emergency))
        self.rows = {}

    def flows(self, injection, state=0):
        """MW in original row order, outage row zero. One vector or buses x periods."""
        f, lu, _ = self.states[state]
        return f @ lu.solve(np.asarray(injection, float)[self.keep])

    def sensitivity(self, state, line):
        """One oriented PTDF row, zero-based indices, withdrawal at reference."""
        key = (state, line)
        if key not in self.rows:
            f, lu, _ = self.states[state]
            h = np.zeros(self.n)
            h[self.keep] = lu.solve(f.getrow(line).toarray().ravel(), trans="T")
            self.rows[key] = h
        return self.rows[key]

    def clear(self, cost, constraints, X, buses, load, limits, hours, *, pricing=False):
        """CVXPY cost expression in dollars, resource MW X[resource,t], native buses.
        load[bus_row,t] is fixed signed MW. limits[line] are case-specific intact MW.
        Supply includes all dispatchable net injections. Provide non-network rules only.
        pricing=True requires a continuous problem with schedules fixed as constants.
        """
        import cvxpy as cp
        d, lim, hrs = map(lambda x: np.asarray(x, float), (load, limits, hours))
        at = np.array([self.idx[int(b)] for b in buses])
        assert X.shape == (len(at), len(hrs)) and d.shape == (self.n, len(hrs))
        assert lim.shape == (self.m,) and np.all(lim > 0) and np.all(hrs > 0)
        balance = cp.sum(X, axis=0) == d.sum(axis=0)
        active = set()
        # Cached rows are valid for all demands and ratings on this topology.
        active.update(self.rows)
        while True:
            cons = [*constraints, balance]
            if active:
                keys = sorted(active)
                H = np.stack([self.sensitivity(*key) for key in keys])
                cap = np.array([self.states[s][2]*lim[k] for s, k in keys])[:, None]
                F = H[:, at] @ X - H @ d
                upper, lower = F <= cap, -F <= cap
                cons.extend((upper, lower))
            prob = cp.Problem(cp.Minimize(cost), cons)
            mip = prob.is_mixed_integer()
            if mip and pricing:
                raise ValueError("Rebuild pricing without integer variables")
            prob.solve(solver="HIGHS", mip_rel_gap=0.0, mip_abs_gap=1e-4,
                       mip_feasibility_tolerance=1e-7, primal_feasibility_tolerance=1e-8,
                       dual_feasibility_tolerance=1e-8, ignore_dpp=True)
            if prob.status != cp.OPTIMAL:
                raise RuntimeError(prob.status)
            info = prob.solver_stats.extra_stats
            gap = abs(info.objective_function_value - info.mip_dual_bound) if mip else 0.0
            if not gap <= 1e-3:
                raise RuntimeError(f"Unresolved absolute MIP gap: {gap}")
            p = -d.copy()
            np.add.at(p, at, X.value)
            if np.max(abs(p.sum(axis=0))) > 1e-5:
                raise RuntimeError("Power imbalance")
            add = set()
            worst = 0.0
            for s, (_, _, scale) in enumerate(self.states):
                flow = self.flows(p, s)
                if s == 0:
                    intact = flow
                excess = abs(flow).max(axis=1) - scale*lim
                worst = max(worst, float(excess.max()))
                for k in np.flatnonzero(excess > -1e-6):
                    if (s, k) not in active:
                        add.add((s, k))
            if not add:
                if worst > 1e-5:
                    raise RuntimeError(f"Residual line violation {worst} MW")
                break
            active.update(add)
        lmp = None
        if pricing:
            # d(cost)/d(load): the same load enters both total balance and every cut.
            lmp = np.broadcast_to(-balance.dual_value, d.shape).copy()
            if active:
                lmp += H.T @ (lower.dual_value - upper.dual_value)
            lmp /= hrs[None, :]
        return dict(cost=float(prob.value), gap=gap, max_overload=worst,
                    intact_flow=intact.copy(), lmp=lmp, cuts=len(active))
