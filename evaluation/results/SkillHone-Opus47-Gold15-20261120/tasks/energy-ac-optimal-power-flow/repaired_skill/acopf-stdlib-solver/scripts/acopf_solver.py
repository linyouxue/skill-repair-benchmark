#!/usr/bin/env python3
"""
Standard-library-only AC optimal power flow (build, solve, report).

Why this file exists
--------------------
The task images for AC-OPF tasks routinely have **no network access and no
numpy / scipy / casadi**, and no ``sudo``. A solver that imports numpy simply
does not run there, and trying to install one burns the whole budget. Everything
here imports from the standard library only (``json``, ``math``, ``argparse``).

Usage
-----
::

    # one shot: solve and write the report the task asked for
    python3 acopf_solver.py network.json --out report.json

    # or as a library
    from acopf_solver import Network, solve_acopf
    net = Network.load("network.json")
    result = solve_acopf(net)
    print(result["report"]["summary"])

    # self-check the shipped code against finite differences / a synthetic case
    python3 acopf_solver.py --selftest

Method
------
The model is the supplied math-model: minimize the generator cost subject to
the exact AC network equations, generator complex-power bounds, voltage bounds,
branch apparent-power limits and branch angle-difference bounds.

It is solved in **reduced space**: the only free variables are the bus voltage
magnitudes and angles (the reference-bus angles are pinned to 0). At any trial
point the branch flows are computed from the pi-model, so the generator output
implied by a bus is *defined* by the nodal balance

    Pg_bus = P_out + PD + GS |V|^2 ,   Qg_bus = Q_out + QD - BS |V|^2

which means the bus balance is satisfied identically at generator buses; the
remaining balance equations (buses without an in-service generator) and all the
bounds are handled by an augmented Lagrangian, minimised with L-BFGS. That needs
only gradients and no linear algebra library, which is what makes it viable
here. After convergence the dispatch is recovered from the voltages, so the
report is consistent by construction.

Tuning entry points, in the order worth trying if a solve stalls:
``--rho0`` (bigger = tighter feasibility), ``--outer``, ``--inner``,
``--init flat|data``, and ``--vm-clip``.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from typing import Dict, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# Optional reuse of the pi-model / report helpers shipped in the sibling skill.
# Both fall back to the local implementations below when they cannot be found,
# so this file also works when copied on its own.
# ---------------------------------------------------------------------------

_HERE = os.path.dirname(os.path.abspath(__file__))


def _candidate_script_dirs() -> List[str]:
    dirs = [_HERE, os.path.join(_HERE, "..", "..", "ac-branch-pi-model", "scripts")]
    root = _HERE
    for _ in range(5):
        root = os.path.dirname(root)
        if not root or root == os.sep:
            break
        dirs.append(os.path.join(root, "ac-branch-pi-model", "scripts"))
    dirs.append("/skills/ac-branch-pi-model/scripts")
    return dirs


def _import_sibling(module: str):
    for d in _candidate_script_dirs():
        d = os.path.abspath(d)
        if os.path.isfile(os.path.join(d, module + ".py")):
            if d not in sys.path:
                sys.path.insert(0, d)
            try:
                return __import__(module)
            except Exception:  # pragma: no cover - keep going
                continue
    return None


_branch_flows = _import_sibling("branch_flows")
_report_utils = _import_sibling("report_utils")

# ---------------------------------------------------------------------------
# Local pi-model (identical equations; used when the sibling skills are absent)
# ---------------------------------------------------------------------------


def _deg2rad(d: float) -> float:
    return float(d) * math.pi / 180.0


def _series_admittance(r: float, x: float) -> Tuple[float, float]:
    if abs(r) < 1e-12 and abs(x) < 1e-12:
        return 0.0, 0.0
    den = r * r + x * x
    return r / den, -x / den


# ---------------------------------------------------------------------------
# Case data
# ---------------------------------------------------------------------------


class Network:
    """A MATPOWER-format case in per unit, with everything pre-indexed."""

    def __init__(self, data: Dict[str, object]):
        self.baseMVA = float(data.get("baseMVA", 100.0))
        self.bus: List[List[float]] = [[float(v) for v in row] for row in data["bus"]]
        self.gen: List[List[float]] = [[float(v) for v in row] for row in data["gen"]]
        self.branch: List[List[float]] = [[float(v) for v in row] for row in data["branch"]]
        self.gencost: List[List[float]] = [
            [float(v) for v in row] for row in data.get("gencost", [])
        ]

        self.n = len(self.bus)
        self.ng = len(self.gen)
        self.nb = len(self.branch)

        self.bus_ids = [int(row[0]) for row in self.bus]
        self.idx: Dict[int, int] = {bid: i for i, bid in enumerate(self.bus_ids)}

        b = self.baseMVA
        # bus quantities, per unit except the ones needed in MW for the report
        self.PD = [row[2] / b for row in self.bus]
        self.QD = [row[3] / b for row in self.bus]
        self.GS = [row[4] / b for row in self.bus]
        self.BS = [row[5] / b for row in self.bus]
        self.VMAX = [row[11] if len(row) > 11 else 1e9 for row in self.bus]
        self.VMIN = [row[12] if len(row) > 12 else -1e9 for row in self.bus]

        # generators
        self.gen_bus: List[int] = []
        self.gen_on: List[bool] = []
        self.PMIN: List[float] = []
        self.PMAX: List[float] = []
        self.QMIN: List[float] = []
        self.QMAX: List[float] = []
        self.c2: List[float] = []
        self.c1: List[float] = []
        self.c0: List[float] = []
        for k, g in enumerate(self.gen):
            self.gen_bus.append(self.idx[int(g[0])])
            self.gen_on.append((int(g[7]) if len(g) > 7 else 1) == 1)
            self.QMAX.append(g[3] / b)
            self.QMIN.append(g[4] / b)
            self.PMAX.append(g[8] / b)
            self.PMIN.append(g[9] / b)
            row = self.gencost[k] if k < len(self.gencost) else [2.0, 0.0, 0.0, 3.0, 0.0, 0.0, 0.0]
            self.c2.append(float(row[4]) if len(row) > 4 else 0.0)
            self.c1.append(float(row[5]) if len(row) > 5 else 0.0)
            self.c0.append(float(row[6]) if len(row) > 6 else 0.0)

        # Generators grouped by bus.  The network only ever sees the *bus total*
        # of P and Q, so the split between units on the same bus is a small
        # independent economic dispatch (``split_pg`` / ``split_qg``) solved
        # exactly.  What the optimiser must enforce is then the aggregate bounds
        # sum(PMIN) <= Pg_bus <= sum(PMAX) and the same for Q, which is
        # equivalent to every unit staying inside its own box.  A proportional
        # share instead puts a unit with PMAX == PMIN == 0 (a synchronous
        # condenser) at a positive output and drives the reported dispatch
        # outside its own limits - a violation that quietly buys a cheaper
        # looking (and unattainable) cost.
        by_bus: Dict[int, List[int]] = {}
        for k in range(self.ng):
            if self.gen_on[k]:
                by_bus.setdefault(self.gen_bus[k], []).append(k)
        self.gen_buses = sorted(by_bus)
        self.gen_at_bus: Dict[int, List[int]] = by_bus
        self.nongen = [i for i in range(self.n) if i not in by_bus]
        self.PB_LO = [0.0] * self.n
        self.PB_HI = [0.0] * self.n
        self.QB_LO = [0.0] * self.n
        self.QB_HI = [0.0] * self.n
        for bus, ks in by_bus.items():
            self.PB_LO[bus] = sum(self.PMIN[k] for k in ks)
            self.PB_HI[bus] = sum(self.PMAX[k] for k in ks)
            self.QB_LO[bus] = sum(self.QMIN[k] for k in ks)
            self.QB_HI[bus] = sum(self.QMAX[k] for k in ks)

        # branches (keep the original row for reporting / angle bounds)
        self.br: List[Tuple] = []
        for row in self.branch:
            status = int(row[10]) if len(row) > 10 else 1
            if status != 1:
                continue
            i = self.idx[int(row[0])]
            j = self.idx[int(row[1])]
            g, bb = _series_admittance(row[2], row[3])
            bc = row[4] if len(row) > 4 else 0.0
            tap = row[8] if len(row) > 8 else 0.0
            if abs(tap) < 1e-12:
                tap = 1.0
            k1 = 1.0 / tap
            shift = _deg2rad(row[9] if len(row) > 9 else 0.0)
            rate = row[5] / b if len(row) > 5 and row[5] > 0 else 0.0
            amin = row[11] if len(row) > 11 else -360.0
            amax = row[12] if len(row) > 12 else 360.0
            has_ang = (amax < 360.0 - 1e-6) or (amin > -360.0 + 1e-6)
            self.br.append(
                (i, j, g, bb, bc, k1, k1 * k1, shift, rate, _deg2rad(amin), _deg2rad(amax), has_ang)
            )

        # reference buses (type 3); fall back to the first in-service generator bus
        refs = [i for i, row in enumerate(self.bus) if len(row) > 1 and int(row[1]) == 3]
        if not refs and self.gen_buses:
            refs = [self.gen_buses[0]]
        self.refs = refs

        # cost normalisation so the penalty weights are O(1)
        scale = sum(abs(self.c1[k]) * self.PMAX[k] for k in range(self.ng))
        self.cost_scale = max(1.0, scale)

    # -- construction -------------------------------------------------------
    @classmethod
    def load(cls, path: str) -> "Network":
        with open(path) as fh:
            return cls(json.load(fh))

    # -- state --------------------------------------------------------------
    def evaluate(self, Vm: Sequence[float], Va: Sequence[float]) -> Dict[str, List[float]]:
        """Branch flows (pu) and per-bus injections (pu) at the trial voltages."""
        n = self.n
        nb = len(self.br)
        Pout = [0.0] * n
        Qout = [0.0] * n
        Pij = [0.0] * nb
        Qij = [0.0] * nb
        Pji = [0.0] * nb
        Qji = [0.0] * nb
        cos, sin = math.cos, math.sin
        for l in range(nb):
            i, j, g, b, bc, k1, k2, shift, rate, amin, amax, has_ang = self.br[l]
            vmi = Vm[i]
            vmj = Vm[j]
            d = Va[i] - Va[j] - shift
            c = cos(d)
            s = sin(d)
            u = vmi * vmj * k1
            gcb = g * c + b * s
            gsb = g * s - b * c
            p_ij = g * vmi * vmi * k2 - u * gcb
            q_ij = -(b + 0.5 * bc) * vmi * vmi * k2 - u * gsb
            p_ji = g * vmj * vmj - u * (g * c - b * s)
            q_ji = -(b + 0.5 * bc) * vmj * vmj + u * (g * s + b * c)
            Pij[l] = p_ij
            Qij[l] = q_ij
            Pji[l] = p_ji
            Qji[l] = q_ji
            Pout[i] += p_ij
            Qout[i] += q_ij
            Pout[j] += p_ji
            Qout[j] += q_ji
        return {"Pij": Pij, "Qij": Qij, "Pji": Pji, "Qji": Qji, "Pout": Pout, "Qout": Qout}

    def p_marginal(self, k: int, p_pu: float) -> float:
        """Marginal cost of unit ``k`` at ``p_pu`` (currency per pu)."""
        return (2.0 * self.c2[k] * p_pu * self.baseMVA + self.c1[k]) * self.baseMVA

    def cost_of_pg(self, Pg: Sequence[float]) -> float:
        """Cost of a per-unit dispatch (gencost polynomials are in MW)."""
        total = 0.0
        for k in range(self.ng):
            p = float(Pg[k]) * self.baseMVA
            total += self.c2[k] * p * p + self.c1[k] * p + self.c0[k]
        return total

    def _waterfill(self, ks: Sequence[int], total_pu: float) -> Tuple[List[float], float]:
        """Cheapest split of ``total_pu`` over the units ``ks`` (per unit).

        Solves min sum_k c2_k P_k^2 + c1_k P_k + c0_k subject to
        sum_k P_k = total_pu and PMIN <= P_k <= PMAX by equalising the marginal
        cost (bisection on the multiplier).  Returns the outputs and
        ``dValue/dtotal`` in currency per pu, which is the marginal cost.

        Outside the aggregate range the split saturates at the bound and the
        value function is flat, so the marginal returned there is zero; giving
        the bound's own marginal instead would overstate d(cost)/dV exactly at
        the infeasible points where a solver spends most of its iterations.
        """
        b = self.baseMVA
        if not ks:
            return [], 0.0
        if len(ks) == 1:
            k = ks[0]
            lo, hi = self.PMIN[k], self.PMAX[k]
            if total_pu < lo:
                return [lo], 0.0
            if total_pu > hi:
                return [hi], 0.0
            return [total_pu], self.p_marginal(k, total_pu)
        target = total_pu * b
        lo_sum = sum(self.PMIN[k] * b for k in ks)
        hi_sum = sum(self.PMAX[k] * b for k in ks)
        if target <= lo_sum:
            return [self.PMIN[k] for k in ks], 0.0
        if target >= hi_sum:
            return [self.PMAX[k] for k in ks], 0.0

        # A linear cost curve (c2 == 0) is a step in the marginal cost; give it
        # a vanishing curvature so the allocation stays a continuous, strictly
        # monotone function of lambda.  The band is 1e-6 currency units wide, so
        # the dispatch it implies is the exact step to double precision.
        tiny = {}
        for k in ks:
            span = max(self.PMAX[k] - self.PMIN[k], 1e-6) * b
            tiny[k] = 5e-7 / span

        def alloc(lam: float) -> List[float]:
            out = []
            for k in ks:
                lo, hi = self.PMIN[k] * b, self.PMAX[k] * b
                c2 = self.c2[k] if self.c2[k] > 0.0 else tiny[k]
                p = (lam - self.c1[k]) / (2.0 * c2)
                out.append(lo if p < lo else (hi if p > hi else p))
            return out

        # Bracket wide enough that the total is inside it: a linear-cost unit
        # jumps at exactly its own price, so the ends must sit strictly outside
        # the cheapest and dearest marginal cost, not on them.
        # The bisection runs on the marginal cost in currency per MWh (the unit
        # the gencost polynomial is written in); ``p_marginal`` returns it per
        # pu, so divide by baseMVA before bracketing.  Mixing the two makes
        # every unit saturate and the "dispatch" is then simply all PMAX.
        a = min(self.p_marginal(k, self.PMIN[k]) / b for k in ks)
        c = max(self.p_marginal(k, self.PMAX[k]) / b for k in ks)
        pad = max(1e-6, 1e-1 * (c - a))
        a -= pad
        c += pad
        for _ in range(80):
            m = 0.5 * (a + c)
            if sum(alloc(m)) < target:
                a = m
            else:
                c = m
            if c - a <= 1e-13 * max(1.0, abs(c)):
                break
        lam = 0.5 * (a + c)
        p_mw = alloc(lam)
        # when a linear-cost unit sits exactly on its own price its output jumps
        # between the bounds; push the residual onto units that still have room
        # so the total is reproduced exactly
        res = target - sum(p_mw)
        if abs(res) > 1e-9:
            # Adding output goes to the cheapest free unit; removing it must come
            # off the most expensive one first, or the "correction" undoes the
            # water-filling it is meant to finish.
            order = sorted(range(len(ks)), key=lambda j: self.p_marginal(ks[j], p_mw[j] / b))
            if res < 0:
                order.reverse()
            for j in order:
                k = ks[j]
                room = (self.PMAX[k] * b - p_mw[j]) if res > 0 else (p_mw[j] - self.PMIN[k] * b)
                if room <= 0.0:
                    continue
                step = room if room < abs(res) else abs(res)
                p_mw[j] += step if res > 0 else -step
                res -= step if res > 0 else -step
                if abs(res) <= 1e-9:
                    break
        return [v / b for v in p_mw], lam * b

    def split_pg(self, bus: int, total_pu: float) -> Tuple[List[float], float]:
        """Cheapest split of one bus's P total over the units on that bus."""
        return self._waterfill(self.gen_at_bus[bus], total_pu)

    def dispatch_total(self, total_pu: float) -> List[float]:
        """Network-free merit-order dispatch of a system-wide P total.

        This is the exact cheapest way to serve ``total_pu`` with no network, so
        its cost is a genuine lower bound on any feasible AC dispatch: the
        network can only add losses and binding limits, and the cost is
        non-decreasing in the total served.  (Sorting the units by ``c1`` and
        filling them in that order, the obvious shortcut, is *not* a bound when
        the cost polynomials are quadratic: a unit with a higher ``c1`` but a
        flat cost curve can be cheaper at the margin.)
        """
        ks = [k for k in range(self.ng) if self.gen_on[k]]
        return self._waterfill(ks, total_pu)[0]

    def split_qg(self, bus: int, total_pu: float) -> List[float]:
        """Split a bus total Q over its units, inside each unit's Q box.

        Reactive output carries no cost, so any feasible split is equivalent;
        one linear interpolation between the aggregate QMIN and QMAX keeps every
        unit inside its own limits.
        """
        ks = self.gen_at_bus[bus]
        if len(ks) == 1:
            k = ks[0]
            lo, hi = self.QMIN[k], self.QMAX[k]
            return [lo if total_pu < lo else (hi if total_pu > hi else total_pu)]
        span = self.QB_HI[bus] - self.QB_LO[bus]
        t = 0.0 if span <= 0.0 else (total_pu - self.QB_LO[bus]) / span
        t = 1.0 if t > 1.0 else (0.0 if t < 0.0 else t)
        out = [self.QMIN[k] + t * (self.QMAX[k] - self.QMIN[k]) for k in ks]
        res = total_pu - sum(out)
        if abs(res) > 1e-12:
            for j, k in enumerate(ks):
                room = (self.QMAX[k] - out[j]) if res > 0 else (out[j] - self.QMIN[k])
                if room <= 0.0:
                    continue
                step = room if room < abs(res) else abs(res)
                out[j] += step if res > 0 else -step
                res -= step if res > 0 else -step
                if abs(res) <= 1e-12:
                    break
        return out

    def dispatch(self, Vm: Sequence[float], st: Dict[str, List[float]]) -> Tuple[List[float], List[float], List[float], List[float]]:
        """Return (Pg_bus, Qg_bus, Pg_gen, Qg_gen) in per unit.

        Bus totals come from the nodal balance; the split over co-located units
        is the exact economic dispatch, so every unit lands inside its own box
        whenever the bus total itself is feasible.
        """
        n = self.n
        Pout, Qout = st["Pout"], st["Qout"]
        Pg_bus = [0.0] * n
        Qg_bus = [0.0] * n
        for i in range(n):
            v2 = Vm[i] * Vm[i]
            Pg_bus[i] = Pout[i] + self.PD[i] + self.GS[i] * v2
            Qg_bus[i] = Qout[i] + self.QD[i] - self.BS[i] * v2
        Pg = [0.0] * self.ng
        Qg = [0.0] * self.ng
        for bus in self.gen_buses:
            ks = self.gen_at_bus[bus]
            for k, v in zip(ks, self.split_pg(bus, Pg_bus[bus])[0]):
                Pg[k] = v
            for k, v in zip(ks, self.split_qg(bus, Qg_bus[bus])):
                Qg[k] = v
        return Pg_bus, Qg_bus, Pg, Qg


    # -- gradient of a flow-weighted sum ------------------------------------
    def flow_grad(
        self,
        Vm: Sequence[float],
        Va: Sequence[float],
        st: Dict[str, List[float]],
        wP: Sequence[float],
        wQ: Sequence[float],
        wSij: Sequence[float],
        wSji: Sequence[float],
        gVm: List[float],
        gVa: List[float],
    ) -> None:
        """Add d/dV of  sum_bus(wP*Pout + wQ*Qout) + sum_branch(wSij|Sij| + wSji|Sji|).

        Accumulates into ``gVm`` / ``gVa`` in place. All weights are ordinary
        multipliers, so any constraint built from Pout/Qout//S can reuse this.
        """
        Pij, Qij, Pji, Qji = st["Pij"], st["Qij"], st["Pji"], st["Qji"]
        cos, sin, sqrt = math.cos, math.sin, math.sqrt
        for l in range(len(self.br)):
            i, j, g, b, bc, k1, k2, shift, rate, amin, amax, has_ang = self.br[l]
            a = wP[i]
            bq = wQ[i]
            c_ = wP[j]
            d_ = wQ[j]
            if wSij[l]:
                sij = sqrt(Pij[l] * Pij[l] + Qij[l] * Qij[l])
                if sij > 1e-12:
                    f = wSij[l] / sij
                    a += f * Pij[l]
                    bq += f * Qij[l]
            if wSji[l]:
                sji = sqrt(Pji[l] * Pji[l] + Qji[l] * Qji[l])
                if sji > 1e-12:
                    f = wSji[l] / sji
                    c_ += f * Pji[l]
                    d_ += f * Qji[l]
            if a == 0.0 and bq == 0.0 and c_ == 0.0 and d_ == 0.0:
                continue

            vmi = Vm[i]
            vmj = Vm[j]
            dd = Va[i] - Va[j] - shift
            c = cos(dd)
            s = sin(dd)
            u = vmi * vmj * k1
            bc2 = b + 0.5 * bc

            # derivatives of the four flows w.r.t. (vmi, vmj, ti, tj)
            dPij_dvi = 2.0 * g * vmi * k2 - vmj * k1 * (g * c + b * s)
            dPij_dvj = -vmi * k1 * (g * c + b * s)
            dPij_dti = u * (g * s - b * c)
            dPij_dtj = -dPij_dti

            dQij_dvi = -2.0 * bc2 * vmi * k2 - vmj * k1 * (g * s - b * c)
            dQij_dvj = -vmi * k1 * (g * s - b * c)
            dQij_dti = -u * (g * c + b * s)
            dQij_dtj = -dQij_dti

            dPji_dvi = -vmj * k1 * (g * c - b * s)
            dPji_dvj = 2.0 * g * vmj - vmi * k1 * (g * c - b * s)
            dPji_dti = u * (g * s + b * c)
            dPji_dtj = -dPji_dti

            dQji_dvi = vmj * k1 * (g * s + b * c)
            dQji_dvj = -2.0 * bc2 * vmj + vmi * k1 * (g * s + b * c)
            dQji_dti = u * (g * c - b * s)
            dQji_dtj = -dQji_dti

            gVm[i] += a * dPij_dvi + bq * dQij_dvi + c_ * dPji_dvi + d_ * dQji_dvi
            gVm[j] += a * dPij_dvj + bq * dQij_dvj + c_ * dPji_dvj + d_ * dQji_dvj
            gVa[i] += a * dPij_dti + bq * dQij_dti + c_ * dPji_dti + d_ * dQji_dti
            gVa[j] += a * dPij_dtj + bq * dQij_dtj + c_ * dPji_dtj + d_ * dQji_dtj

    # -- sparse first-derivative rows (for diagonal scaling / diagnostics) --
    def flow_jacobians(self, Vm: Sequence[float], Va: Sequence[float]):
        """First derivatives of the branch flows and bus injections.

        Returns ``(JP, JQ, br_derivs)`` where ``JP[i]`` / ``JQ[i]`` are dicts
        mapping variable index (Vm: ``i``, Va: ``n + i``) to the derivative of
        ``Pout[i]`` / ``Qout[i]``, and ``br_derivs[l]`` is the tuple
        ``(dPij, dQij, dPji, dQji)`` of 4-entry lists ordered
        ``[dv_i, dv_j, dtheta_i, dtheta_j]``.  Used to build a diagonal
        preconditioner for the inner L-BFGS (without a Hessian the penalty
        subproblem is badly conditioned and L-BFGS stalls on tight cases).
        """
        n = self.n
        nb = len(self.br)
        Vm = list(Vm)
        Va = list(Va)
        JP = [{} for _ in range(n)]
        JQ = [{} for _ in range(n)]
        br_derivs = []
        cos, sin = math.cos, math.sin
        for l in range(nb):
            i, j, g, b, bc, k1, k2, shift, rate, amin, amax, has_ang = self.br[l]
            vi = Vm[i]
            vj = Vm[j]
            d = Va[i] - Va[j] - shift
            c = cos(d)
            sn = sin(d)
            A = g * c + b * sn
            B = g * sn - b * c
            C = g * c - b * sn
            D = g * sn + b * c
            A2 = -g * sn + b * c
            B2 = b + 0.5 * bc
            dPij = [2.0 * g * k2 * vi - k1 * vj * A, -k1 * vi * A,
                    -k1 * vi * vj * A2, k1 * vi * vj * A2]
            dQij = [-2.0 * B2 * k2 * vi - k1 * vj * B, -k1 * vi * B,
                    -k1 * vi * vj * A, k1 * vi * vj * A]
            dPji = [-k1 * vj * C, 2.0 * g * vj - k1 * vi * C,
                    k1 * vi * vj * D, -k1 * vi * vj * D]
            dQji = [k1 * vj * D, -2.0 * B2 * vj + k1 * vi * D,
                    k1 * vi * vj * C, -k1 * vi * vj * C]
            br_derivs.append((dPij, dQij, dPji, dQji))
            for coef, var in zip(dPij, (i, j, n + i, n + j)):
                if coef:
                    JP[i][var] = JP[i].get(var, 0.0) + coef
            for coef, var in zip(dPji, (i, j, n + i, n + j)):
                if coef:
                    JP[j][var] = JP[j].get(var, 0.0) + coef
            for coef, var in zip(dQij, (i, j, n + i, n + j)):
                if coef:
                    JQ[i][var] = JQ[i].get(var, 0.0) + coef
            for coef, var in zip(dQji, (i, j, n + i, n + j)):
                if coef:
                    JQ[j][var] = JQ[j].get(var, 0.0) + coef
        for i in self.gen_buses:
            v = JP[i].get(i, 0.0) + 2.0 * self.GS[i] * Vm[i]
            if v:
                JP[i][i] = v
            else:
                JP[i].pop(i, None)
            v = JQ[i].get(i, 0.0) - 2.0 * self.BS[i] * Vm[i]
            if v:
                JQ[i][i] = v
            else:
                JQ[i].pop(i, None)
        return JP, JQ, br_derivs

    # -- report -------------------------------------------------------------
    def report(
        self,
        Vm: Sequence[float],
        Va: Sequence[float],
        solver_status: str = "optimal",
        top_n: int = 10,
        Pg: Optional[Sequence[float]] = None,
        Qg: Optional[Sequence[float]] = None,
    ) -> Dict[str, object]:
        """Assemble the report at a solved point.

        ``Pg``/``Qg`` are the dispatch belonging to the point; pass them whenever
        the optimiser has them (it always does) so the report shows the solved
        dispatch rather than one re-derived from the voltages.
        """
        st = self.evaluate(Vm, Va)
        if Pg is None or Qg is None:
            _, _, Pg, Qg = self.dispatch(Vm, st)

        if _report_utils is not None:
            return _report_utils.build_report(
                self.bus,
                self.gen,
                self.branch,
                self.gencost,
                list(Vm),
                list(Va),
                Pg,
                Qg,
                baseMVA=self.baseMVA,
                solver_status=solver_status,
                top_n=top_n,
            )
        return self._report_local(Vm, Va, st, Pg, Qg, solver_status, top_n)

    def _report_local(self, Vm, Va, st, Pg, Qg, solver_status, top_n) -> Dict[str, object]:
        b = self.baseMVA
        cost = 0.0
        for k in range(self.ng):
            p = Pg[k] * b
            cost += self.c2[k] * p * p + self.c1[k] * p + self.c0[k]
        total_gen_MW = sum(Pg) * b
        total_gen_MVAr = sum(Qg) * b
        total_load_MW = sum(row[2] for row in self.bus)
        total_load_MVAr = sum(row[3] for row in self.bus)

        summary = {
            "total_cost_per_hour": cost,
            "total_load_MW": total_load_MW,
            "total_load_MVAr": total_load_MVAr,
            "total_generation_MW": total_gen_MW,
            "total_generation_MVAr": total_gen_MVAr,
            "total_losses_MW": total_gen_MW - total_load_MW,
            "solver_status": solver_status,
        }
        generators = []
        for k, g in enumerate(self.gen):
            generators.append(
                {
                    "id": k + 1,
                    "bus": int(g[0]),
                    "pg_MW": Pg[k] * b,
                    "qg_MVAr": Qg[k] * b,
                    "pmin_MW": float(g[9]),
                    "pmax_MW": float(g[8]),
                    "qmin_MVAr": float(g[4]),
                    "qmax_MVAr": float(g[3]),
                }
            )
        buses = []
        for i, row in enumerate(self.bus):
            buses.append(
                {
                    "id": int(row[0]),
                    "vm_pu": float(Vm[i]),
                    "va_deg": math.degrees(Va[i]),
                    "vmin_pu": float(row[12]) if len(row) > 12 else 0.0,
                    "vmax_pu": float(row[11]) if len(row) > 11 else 0.0,
                }
            )
        rows = []
        for l, row in enumerate(self.branch):
            if not (int(row[10]) if len(row) > 10 else 1) == 1:
                continue
            rate = float(row[5])
            # flows of this row from the pi-model (the same equations as evaluate())
            i = self.idx[int(row[0])]
            j = self.idx[int(row[1])]
            g_, b_ = _series_admittance(row[2], row[3])
            tap = row[8] if len(row) > 8 else 0.0
            if abs(tap) < 1e-12:
                tap = 1.0
            k1 = 1.0 / tap
            shift = _deg2rad(row[9] if len(row) > 9 else 0.0)
            dd = Va[i] - Va[j] - shift
            c, s = math.cos(dd), math.sin(dd)
            u = Vm[i] * Vm[j] * k1
            bc = row[4] if len(row) > 4 else 0.0
            p_ij = g_ * Vm[i] * Vm[i] * k1 * k1 - u * (g_ * c + b_ * s)
            q_ij = -(b_ + 0.5 * bc) * Vm[i] * Vm[i] * k1 * k1 - u * (g_ * s - b_ * c)
            p_ji = g_ * Vm[j] * Vm[j] - u * (g_ * c - b_ * s)
            q_ji = -(b_ + 0.5 * bc) * Vm[j] * Vm[j] + u * (g_ * s + b_ * c)
            s_from = math.hypot(p_ij, q_ij) * b
            s_to = math.hypot(p_ji, q_ji) * b
            rows.append(
                {
                    "from_bus": int(row[0]),
                    "to_bus": int(row[1]),
                    "loading_pct": 100.0 * max(s_from, s_to) / rate if rate > 0 else 0.0,
                    "flow_from_MVA": s_from,
                    "flow_to_MVA": s_to,
                    "limit_MVA": rate,
                }
            )
        rows.sort(key=lambda r: r["loading_pct"], reverse=True)

        mmP = 0.0
        mmQ = 0.0
        Pg_bus = [0.0] * self.n
        Qg_bus = [0.0] * self.n
        for k in range(self.ng):
            if self.gen_on[k]:
                Pg_bus[self.gen_bus[k]] += Pg[k]
                Qg_bus[self.gen_bus[k]] += Qg[k]
        max_v = 0.0
        for i in range(self.n):
            v2 = Vm[i] * Vm[i]
            rp = Pg_bus[i] - self.PD[i] - self.GS[i] * v2 - st["Pout"][i]
            rq = Qg_bus[i] - self.QD[i] + self.BS[i] * v2 - st["Qout"][i]
            mmP = max(mmP, abs(rp))
            mmQ = max(mmQ, abs(rq))
            max_v = max(max_v, Vm[i] - self.VMAX[i], self.VMIN[i] - Vm[i])
        max_over = 0.0
        for l in range(len(self.br)):
            i, j, g, b_, bc, k1, k2, shift, rate, amin, amax, has_ang = self.br[l]
            if rate <= 0:
                continue
            s_ij = math.hypot(st["Pij"][l], st["Qij"][l])
            s_ji = math.hypot(st["Pji"][l], st["Qji"][l])
            # `rate` in self.br is per unit (raw MVA / baseMVA), s_* are per
            # unit too, so scale the excess by baseMVA to report MVA
            max_over = max(max_over, (max(s_ij, s_ji) - rate) * b)

        return {
            "summary": summary,
            "generators": generators,
            "buses": buses,
            "most_loaded_branches": rows[:top_n],
            "feasibility_check": {
                "max_p_mismatch_MW": mmP * b,
                "max_q_mismatch_MVAr": mmQ * b,
                "max_voltage_violation_pu": max(0.0, max_v),
                "max_branch_overload_MVA": max(0.0, max_over),
            },
        }


# ---------------------------------------------------------------------------
# Optimiser
# ---------------------------------------------------------------------------


class Objective:
    """Augmented-Lagrangian view of the reduced-space ACOPF problem.

    Free variables are the bus voltage magnitudes and angles (reference-bus
    angles are held at zero).  At any trial point the branch flows come from the
    pi-model, so the power leaving a bus *defines* that bus's generation; the
    split of that bus total between co-located units is the exact economic
    dispatch of ``Network.split_pg``.  Every reported unit therefore lands inside
    its own box and the reported cost is the cheapest way to serve the implied
    bus totals -- generation is never a free variable that could drift away from
    the flows.

    The remaining balance equations (buses with no in-service generator) and
    every bound are handled with an augmented Lagrangian, which keeps the inner
    problem unconstrained: all it needs is the analytic gradient, which is why
    this runs on images without numpy.
    """

    def __init__(self, net: Network, rho: float = 1.0, cost_weight: float = 1.0, bound_margin: float = 1e-6):
        self.net = net
        self.rho = rho
        self.cost_weight = cost_weight
        # a hair of slack inside every bound, so the reported point is strictly
        # feasible instead of sitting a rounding error outside a limit
        self.margin_eps = bound_margin
        self.rho_eq = rho
        n = net.n
        self.lamP = [0.0] * n
        self.lamQ = [0.0] * n  # equality multipliers (buses without generation)
        self.n_ineq = self._n_ineq()
        self.mu = [0.0] * self.n_ineq
        # Reference angles are a pure gauge choice: hold them at zero and keep
        # them out of the step, so they can never drift.
        self.pinned = [n + r for r in net.refs]
        # Tolerance each constraint is judged with, aligned with the order the
        # inequalities are pushed in ``evaluate``.  Dividing the raw violation by
        # it gives the "how many tolerances outside the limit" number a checker
        # would compute, which is the only sensible way to compare a 1e-6 pu
        # voltage excess with a 1e-3 MW balance residual.
        b = net.baseMVA
        scale: List[float] = []
        for _ in range(net.n):
            scale.append(1.0 / 1e-6)
            scale.append(1.0 / 1e-6)
        for _ in net.gen_buses:
            scale.append(b / 1e-4)
            scale.append(b / 1e-4)
            scale.append(b / 1e-2)
            scale.append(b / 1e-2)
        for _ in net.br:
            scale.append(b / 1e-3)
            scale.append(b / 1e-3)
            scale.append(1.0 / 1e-4)
            scale.append(1.0 / 1e-4)
        assert len(scale) == self.n_ineq
        self.h_scale = scale

    def _n_ineq(self) -> int:
        net = self.net
        # voltage bounds (2 per bus), aggregate P and Q bounds at generator
        # buses (4 per such bus) and two-sided branch MVA + angle bounds (4 per
        # branch).  Absent limits contribute a slack placeholder so the
        # multiplier indices stay aligned across iterations.
        return 2 * net.n + 4 * len(net.gen_buses) + 4 * len(net.br)

    # -- core ---------------------------------------------------------------
    def evaluate(self, x: Sequence[float], need_grad: bool = True):
        net = self.net
        n = net.n
        b = net.baseMVA
        Vm = x[:n]
        Va = x[n:]
        st = net.evaluate(Vm, Va)

        Pout, Qout = st["Pout"], st["Qout"]
        Pg_bus = [0.0] * n
        Qg_bus = [0.0] * n
        Pg = [0.0] * net.ng
        Qg = [0.0] * net.ng
        lam_bus = [0.0] * n
        cost = 0.0
        for bus in net.gen_buses:
            v2 = Vm[bus] * Vm[bus]
            pb = Pout[bus] + net.PD[bus] + net.GS[bus] * v2
            qb = Qout[bus] + net.QD[bus] - net.BS[bus] * v2
            Pg_bus[bus] = pb
            Qg_bus[bus] = qb
            ks = net.gen_at_bus[bus]
            vals, lam = net.split_pg(bus, pb)
            for k, p in zip(ks, vals):
                Pg[k] = p
                p_mw = p * b
                cost += net.c2[k] * p_mw * p_mw + net.c1[k] * p_mw + net.c0[k]
            lam_bus[bus] = lam
            for k, q in zip(ks, net.split_qg(bus, qb)):
                Qg[k] = q

        cw = self.cost_weight / net.cost_scale
        f = self.cost_weight * cost / net.cost_scale

        wP = [0.0] * n
        wQ = [0.0] * n
        gVm = [0.0] * n
        gVa = [0.0] * n
        wSij = [0.0] * len(net.br)
        wSji = [0.0] * len(net.br)

        for bus in net.gen_buses:
            wP[bus] += cw * lam_bus[bus]
            gVm[bus] += cw * lam_bus[bus] * 2.0 * net.GS[bus] * Vm[bus]

        # equality residuals at buses with no in-service generator
        eq_res = []
        for i in net.nongen:
            v2 = Vm[i] * Vm[i]
            rp = Pout[i] + net.PD[i] + net.GS[i] * v2
            rq = Qout[i] + net.QD[i] - net.BS[i] * v2
            eq_res.append((i, rp, rq))
            wp = self.lamP[i] + self.rho_eq * rp
            wq = self.lamQ[i] + self.rho_eq * rq
            wP[i] += wp
            wQ[i] += wq
            gVm[i] += wp * 2.0 * net.GS[i] * Vm[i]
            gVm[i] += wq * (-2.0 * net.BS[i] * Vm[i])
            f += (self.lamP[i] + 0.5 * self.rho_eq * rp) * rp
            f += (self.lamQ[i] + 0.5 * self.rho_eq * rq) * rq

        # inequalities: h <= 0
        h_list: List[float] = []
        idx = 0

        def push(h: float, extras: List[Tuple[str, int, float]] = ()):
            nonlocal f, idx
            mu = self.mu[idx]
            t = mu + self.rho * h
            if t <= 0.0:
                f += -0.5 * mu * mu / self.rho
            else:
                f += (t * t - mu * mu) / (2.0 * self.rho)
                w = t
                for kind, j, coef in extras:
                    if kind == "vm":
                        gVm[j] += w * coef
                    elif kind == "va":
                        gVa[j] += w * coef
                    elif kind == "vp":
                        wP[j] += w * coef
                    elif kind == "vq":
                        wQ[j] += w * coef
                    elif kind == "sij":
                        wSij[j] += w * coef
                    elif kind == "sji":
                        wSji[j] += w * coef
            h_list.append(h)
            idx += 1

        m = self.margin_eps
        for i in range(n):
            push(Vm[i] - (net.VMAX[i] - m), [("vm", i, 1.0)])
            push((net.VMIN[i] + m) - Vm[i], [("vm", i, -1.0)])
        for bus in net.gen_buses:
            push(
                Pg_bus[bus] - (net.PB_HI[bus] - m),
                [("vp", bus, 1.0), ("vm", bus, 2.0 * net.GS[bus] * Vm[bus])],
            )
            push(
                (net.PB_LO[bus] + m) - Pg_bus[bus],
                [("vp", bus, -1.0), ("vm", bus, -2.0 * net.GS[bus] * Vm[bus])],
            )
            push(
                Qg_bus[bus] - (net.QB_HI[bus] - m),
                [("vq", bus, 1.0), ("vm", bus, -2.0 * net.BS[bus] * Vm[bus])],
            )
            push(
                (net.QB_LO[bus] + m) - Qg_bus[bus],
                [("vq", bus, -1.0), ("vm", bus, 2.0 * net.BS[bus] * Vm[bus])],
            )
        for l in range(len(net.br)):
            i, j, g, bb, bc, k1, k2, shift, rate, amin, amax, has_ang = net.br[l]
            if rate > 0:
                push(
                    math.hypot(st["Pij"][l], st["Qij"][l]) - (rate - m),
                    [("sij", l, 1.0)],
                )
                push(
                    math.hypot(st["Pji"][l], st["Qji"][l]) - (rate - m),
                    [("sji", l, 1.0)],
                )
            else:
                push(-1e6)
                push(-1e6)
            if has_ang:
                d = Va[i] - Va[j]
                push(d - amax, [("va", i, 1.0), ("va", j, -1.0)])
                push(amin - d, [("va", i, -1.0), ("va", j, 1.0)])
            else:
                push(-1e6)
                push(-1e6)

        info = {
            "h": h_list,
            "Pg": Pg,
            "Qg": Qg,
            "Vm": Vm,
            "Va": Va,
            "eq": eq_res,
            "Pg_bus": Pg_bus,
            "Qg_bus": Qg_bus,
            "cost": cost,
        }
        if not need_grad:
            return f, None, info

        net.flow_grad(Vm, Va, st, wP, wQ, wSij, wSji, gVm, gVa)
        for r in net.refs:
            gVa[r] = 0.0
        return f, gVm + gVa, info

    # -- multiplier updates --------------------------------------------------
    def update_multipliers(self, info: Dict[str, object]) -> None:
        rho = self.rho
        for i, rp, rq in info["eq"]:
            self.lamP[i] += self.rho_eq * rp
            self.lamQ[i] += self.rho_eq * rq
        h = info["h"]
        for idx in range(self.n_ineq):
            self.mu[idx] = max(0.0, self.mu[idx] + rho * h[idx])

    def max_violation(self, info: Dict[str, object]) -> float:
        """Worst violation in natural units (pu for flow-like quantities)."""
        worst = max([h for h in info["h"]] + [0.0])
        worst = max(worst, max([abs(rp) for _, rp, _ in info["eq"]] + [0.0]))
        worst = max(worst, max([abs(rq) for _, _, rq in info["eq"]] + [0.0]))
        return worst

    def feasibility_margin(self, info: Dict[str, object]) -> float:
        """Worst violation as a multiple of the tolerance it is judged with.

        ``<= 1`` means the point is feasible in every group of constraints
        (balance, voltage, generator boxes, branch ratings, angle differences),
        which is the only definition worth stopping on.
        """
        b = self.net.baseMVA
        worst = 0.0
        for h, s in zip(info["h"], self.h_scale):
            if h > 0.0:
                v = h * s
                if v > worst:
                    worst = v
        for _, rp, rq in info["eq"]:
            v = abs(rp) * b / 1e-3
            if v > worst:
                worst = v
            v = abs(rq) * b / 1e-3
            if v > worst:
                worst = v
        return worst


    def hessian_diag(self, info: Dict[str, object]) -> List[float]:
        """Diagonal of the Gauss-Newton part of the AL objective Hessian.

        Only the ``rho * (dh)^T (dh)`` outer-product terms are kept (plus the
        cost curvature); that is enough to build a diagonal preconditioner.
        Without it the penalty subproblem is so badly conditioned that L-BFGS
        stalls with order-1e-2 voltage violations; diagonal scaling of the
        variables turns the same number of iterations into an order of
        magnitude more progress.
        """
        net = self.net
        n = net.n
        Vm = list(info["Vm"])
        Va = list(info["Va"])
        st = net.evaluate(Vm, Va)
        JP, JQ, br_derivs = net.flow_jacobians(Vm, Va)
        diag = [0.0] * (2 * n)

        def add_row(w: float, entries: Dict[int, float]) -> None:
            if w <= 0.0:
                return
            for k, val in entries.items():
                diag[k] += w * val * val

        for i, _rp, _rq in info["eq"]:
            row_p = dict(JP[i])
            val = row_p.get(i, 0.0) + 2.0 * net.GS[i] * Vm[i]
            if val:
                row_p[i] = val
            else:
                row_p.pop(i, None)
            add_row(self.rho_eq, row_p)
            row_q = dict(JQ[i])
            val = row_q.get(i, 0.0) - 2.0 * net.BS[i] * Vm[i]
            if val:
                row_q[i] = val
            else:
                row_q.pop(i, None)
            add_row(self.rho_eq, row_q)

        h = info["h"]
        mu = self.mu
        rho = self.rho
        idx = 0
        for i in range(n):
            if mu[idx] + rho * h[idx] > 0.0:
                diag[i] += rho
            idx += 1
            if mu[idx] + rho * h[idx] > 0.0:
                diag[i] += rho
            idx += 1
        for bus in net.gen_buses:
            for use_p in (True, True, False, False):
                if mu[idx] + rho * h[idx] > 0.0:
                    add_row(rho, JP[bus] if use_p else JQ[bus])
                idx += 1
        if self.cost_weight != 0.0:
            cw = self.cost_weight / net.cost_scale
            for bus in net.gen_buses:
                pb = info["Pg_bus"][bus]
                dlt = 1e-4
                l1 = net.split_pg(bus, pb + dlt)[1]
                l0 = net.split_pg(bus, pb - dlt)[1]
                dl = (l1 - l0) / (2.0 * dlt)
                if dl > 0.0:
                    add_row(cw * dl, JP[bus])
        for l in range(len(net.br)):
            i, j, g, bb, bc, k1, k2, shift, rate, amin, amax, has_ang = net.br[l]
            base = 2 * n + 4 * len(net.gen_buses) + 4 * l
            dPij, dQij, dPji, dQji = br_derivs[l]
            pij = st["Pij"][l]
            qij = st["Qij"][l]
            pji = st["Pji"][l]
            qji = st["Qji"][l]
            if mu[base] + rho * h[base] > 0.0:
                s_ij = math.hypot(pij, qij)
                if s_ij > 1e-14:
                    row = {}
                    for k_, var in enumerate((i, j, n + i, n + j)):
                        val = (pij * dPij[k_] + qij * dQij[k_]) / s_ij
                        if val:
                            row[var] = val
                    add_row(rho, row)
            if mu[base + 1] + rho * h[base + 1] > 0.0:
                s_ji = math.hypot(pji, qji)
                if s_ji > 1e-14:
                    row = {}
                    for k_, var in enumerate((i, j, n + i, n + j)):
                        val = (pji * dPji[k_] + qji * dQji[k_]) / s_ji
                        if val:
                            row[var] = val
                    add_row(rho, row)
            if has_ang:
                if mu[base + 2] + rho * h[base + 2] > 0.0:
                    diag[n + i] += rho
                    diag[n + j] += rho
                if mu[base + 3] + rho * h[base + 3] > 0.0:
                    diag[n + i] += rho
                    diag[n + j] += rho
        return diag


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def lbfgs(fg, x0: Sequence[float], max_iter: int = 60, m: int = 10, tol: float = 1e-10,
          pinned: Optional[Sequence[int]] = None,
          clip_count: Optional[int] = None,
          deadline: Optional[float] = None):
    """Minimise ``fg`` with L-BFGS + Armijo backtracking. Returns (x, f, g).

    ``pinned`` lists variables that must not move (the reference-bus angles,
    which are a gauge choice rather than a decision).  Their step component is
    zeroed, so they stay exactly where they started.
    """
    n = len(x0)
    if clip_count is None:
        clip_count = n // 2  # first half are bus |V| on the AC reduced model
    x = list(x0)
    f, g, info = fg(x, True)
    if g is None:
        return x, f, None, info
    s_hist: List[List[float]] = []
    y_hist: List[List[float]] = []
    first = True
    for _ in range(max_iter):
        if deadline is not None and time.time() > deadline:
            break
        gn = math.sqrt(_dot(g, g))
        if gn < tol or not math.isfinite(gn):
            break
        q = list(g)
        alphas = []
        for s, y in reversed(list(zip(s_hist, y_hist))):
            sy = _dot(s, y)
            if sy <= 1e-18:
                alphas.append(0.0)
                continue
            a = _dot(s, q) / sy
            alphas.append(a)
            for i in range(n):
                q[i] -= a * y[i]
        if s_hist:
            s, y = s_hist[-1], y_hist[-1]
            sy = _dot(s, y)
            gamma = sy / _dot(y, y) if _dot(y, y) > 0 else 1.0
        else:
            gamma = 1.0 / max(gn, 1e-12) if first else 1.0
        r = [gamma * qi for qi in q]
        for (s, y), a in zip(zip(s_hist, y_hist), reversed(alphas)):
            sy = _dot(s, y)
            if sy <= 1e-18:
                continue
            bcoef = _dot(y, r) / sy
            for i in range(n):
                r[i] += s[i] * (a - bcoef)
        d = [-ri for ri in r]
        if pinned:
            for i in pinned:
                d[i] = 0.0
        slope = _dot(g, d)
        if slope >= 0:  # not a descent direction: fall back to steepest descent
            d = [-gi for gi in g]
            slope = -gn * gn
            gamma = 1.0
        alpha = 1.0
        accepted = False
        for _ls in range(40):
            xn = [x[i] + alpha * d[i] for i in range(n)]
            if pinned:
                for i in pinned:
                    xn[i] = x[i]
            # keep magnitudes sane (on the AC model the first ``clip_count``
            # variables are |V| in pu around 1.0; the DC model passes 0)
            for i in range(clip_count):
                if xn[i] < 1e-3:
                    xn[i] = 1e-3
                elif xn[i] > 3.0:
                    xn[i] = 3.0
            fn, gn_vec, info_n = fg(xn, True)
            if gn_vec is None or not math.isfinite(fn):
                alpha *= 0.5
                continue
            if fn <= f + 1e-4 * alpha * slope:
                accepted = True
                break
            alpha *= 0.5
        if not accepted:
            if s_hist:  # reset the curvature history and retry once
                s_hist.clear()
                y_hist.clear()
                continue
            break
        s = [xn[i] - x[i] for i in range(n)]
        y = [gn_vec[i] - g[i] for i in range(n)]
        if _dot(s, y) > 1e-18:
            s_hist.append(s)
            y_hist.append(y)
            if len(s_hist) > m:
                s_hist.pop(0)
                y_hist.pop(0)
        x, f, g, info = xn, fn, gn_vec, info_n
        first = False
    return x, f, g, info


def lbfgs_scaled(obj: "Objective", x0: Sequence[float], max_iter: int,
                 tol: float, s: Optional[Sequence[float]] = None,
                 deadline: Optional[float] = None):
    """L-BFGS on the AL subproblem in diagonal-scaled coordinates.

    The augmented-Lagrangian penalty Hessian has a huge spread of eigenvalues
    (thousands between the best- and worst-conditioned directions), which makes
    plain L-BFGS stall on tight-band cases.  Changing variables to
    ``x = x_base + s * z`` with ``s_i = 1/sqrt(diag H_i)`` removes most of the
    spread.  Returns ``(x, f, g, info)`` with ``g`` in the original (x) space.
    """
    n_var = len(x0)
    base = list(x0)
    if s is None:
        info0 = obj.evaluate(base, False)[2]
        diag = obj.hessian_diag(info0)
        s = [min(1.0, 1.0 / math.sqrt(d + 1e-8)) for d in diag]
    else:
        s = list(s)
    n_bus = obj.net.n

    def fg(z, need: bool = True):
        xx = [base[i] + s[i] * z[i] for i in range(n_var)]
        for i in range(n_bus):
            if xx[i] < 1e-2:
                xx[i] = 1e-2
            elif xx[i] > 3.0:
                xx[i] = 3.0
        fz, gz, infz = obj.evaluate(xx, need)
        if need and gz is not None:
            gz = [gz[i] * s[i] for i in range(n_var)]
        return fz, gz, infz

    z, fz, gz, info = lbfgs(fg, [0.0] * n_var, max_iter=max_iter, tol=tol,
                            pinned=obj.pinned, clip_count=0, deadline=deadline)
    x = [base[i] + s[i] * z[i] for i in range(n_var)]
    for i in range(n_bus):
        if x[i] < 1e-2:
            x[i] = 1e-2
        elif x[i] > 3.0:
            x[i] = 3.0
    return x, fz, gz, info


def initial_point(net: Network, kind: str = "data") -> List[float]:
    """Starting voltages.

    ``data``  uses the case VM/VA (already near a solution on well-posed data).
    ``flat``  starts every bus at 1.0 pu / 0 rad.
    ``mid``   starts every bus at the midpoint of its [VMIN, VMAX] band, which
              is the safest choice on cases with a tight voltage band (IEEE
              300-style, [0.94, 1.06]): starting on a bound makes the L-BFGS
              line search spend half its time inside the penalty branch.
    """
    Vm = []
    Va = []
    for i, row in enumerate(net.bus):
        lo, hi = net.VMIN[i], net.VMAX[i]
        if kind == "mid" and math.isfinite(lo) and math.isfinite(hi) and lo < hi:
            vm = 0.5 * (lo + hi)
        else:
            vm = row[7] if len(row) > 7 else 1.0
            if not (0.2 < vm < 2.0):
                vm = 1.0
            if kind != "data":
                vm = 1.0
            if math.isfinite(lo) and math.isfinite(hi) and lo < hi:
                # pull a hair inside the band so the first L-BFGS step is not
                # already inside the penalty branch for a bound
                margin = 0.05 * (hi - lo)
                vm = min(max(vm, lo + margin), hi - margin)
        Vm.append(vm)
        va = _deg2rad(row[8]) if (kind == "data" and len(row) > 8) else 0.0
        Va.append(va)
    for r in net.refs:
        Va[r] = 0.0
    return Vm + Va


# ---------------------------------------------------------------------------
# DC-OPF warm start + Newton AC power-flow projection
# ---------------------------------------------------------------------------
#
# The augmented Lagrangian on the full AC problem is reliable at *finding* a
# feasible point, but on large, heavily constrained cases (IEEE 300 and
# relatives) its penalty can settle into a high-cost local optimum before the
# cost has moved.  A DC OPF is convex, cheap and, once converted into an AC
# operating point by a Newton power flow, gives the AC solver an initial point
# near the true economic dispatch.  Nothing here is specific to one case: it is
# the standard "solve a linearised OPF, then project to AC" warm start.


def _dense_solve(A, b):
    """Solve ``A x = b`` by Gaussian elimination with partial pivoting.

    Mutates ``A`` and ``b``.  ``A`` is a plain list of rows of floats (stdlib
    only).  Returns ``None`` when the matrix is singular.
    """
    n = len(A)
    for k in range(n):
        piv = k
        pv = abs(A[k][k])
        for r in range(k + 1, n):
            v = abs(A[r][k])
            if v > pv:
                pv = v
                piv = r
        if pv < 1e-14:
            return None
        if piv != k:
            A[k], A[piv] = A[piv], A[k]
            b[k], b[piv] = b[piv], b[k]
        rowk = A[k]
        akk = rowk[k]
        bk = b[k]
        for r in range(k + 1, n):
            rowr = A[r]
            ark = rowr[k]
            if ark == 0.0:
                continue
            fac = ark / akk
            rowr[k] = fac
            for c in range(k + 1, n):
                rowr[c] -= fac * rowk[c]
            b[r] -= fac * bk
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        rowi = A[i]
        s = b[i]
        for j in range(i + 1, n):
            s -= rowi[j] * x[j]
        x[i] = s / rowi[i]
    return x


def _dc_opf(net: Network, outer: int = 10, inner: int = 150,
            rho0: float = 10.0, rho_growth: float = 3.0,
            rho_max: float = 1e5, verbose: bool = False,
            deadline: Optional[float] = None) -> Optional[Dict[str, object]]:
    """Solve a lossless DC OPF (convex) for a good active-power dispatch.

    The linear DC power flow has the bus injections as a linear function of
    the voltage angles, so the generator output is eliminated exactly as in
    the AC reduced-space model.  The resulting problem is convex (quadratic
    cost, linear bounds) and is solved here with a small augmented Lagrangian +
    L-BFGS on the angles -- cheap because there are no trigonometric or
    reactive terms.
    """
    n = net.n
    b = net.baseMVA
    m = 1e-9
    dcb = []
    for row in net.branch:
        if (int(row[10]) if len(row) > 10 else 1) != 1:
            continue
        x = float(row[3])
        if abs(x) < 1e-8:
            x = 1e-4
        tap = float(row[8]) if len(row) > 8 and abs(row[8]) > 1e-12 else 1.0
        shift = _deg2rad(row[9]) if len(row) > 9 else 0.0
        bdc = 1.0 / (x * tap)
        rate = float(row[5]) / b if len(row) > 5 and row[5] > 0 else 0.0
        amin = row[11] if len(row) > 11 else -360.0
        amax = row[12] if len(row) > 12 else 360.0
        has_ang = (amax < 360.0 - 1e-6) or (amin > -360.0 + 1e-6)
        i = net.idx[int(row[0])]
        j = net.idx[int(row[1])]
        dcb.append((i, j, bdc, shift, rate,
                    _deg2rad(amin), _deg2rad(amax), has_ang))

    nb = len(dcb)
    n_ineq = 2 * len(net.gen_buses) + 4 * nb
    mu = [0.0] * n_ineq
    rho = rho0
    lamP = [0.0] * n
    rho_eq = rho0

    def flows(theta):
        p = [0.0] * nb
        pout = [0.0] * n
        for l, (i, j, bdc, shift, rate, amin, amax, ha) in enumerate(dcb):
            f = bdc * (theta[i] - theta[j] - shift)
            p[l] = f
            pout[i] += f
            pout[j] -= f
        return p, pout

    def evaluate(theta, need_grad=True):
        nonlocal rho
        p, pout = flows(theta)
        wP = [0.0] * n
        pb_at = {}
        cost = 0.0
        for bus in net.gen_buses:
            pb = pout[bus] + net.PD[bus] + net.GS[bus]
            pb_at[bus] = pb
            vals, lam = net.split_pg(bus, pb)
            for k, pv in zip(net.gen_at_bus[bus], vals):
                pm = pv * b
                cost += net.c2[k] * pm * pm + net.c1[k] * pm + net.c0[k]
            wP[bus] += lam / net.cost_scale
        f = cost / net.cost_scale
        # active-power balance at buses with no in-service generator: the DC
        # injection there must equal the load, enforced as an equality
        eq_res = []
        for i in net.nongen:
            rp = pout[i] + net.PD[i] + net.GS[i]
            eq_res.append((i, rp))
            wp = lamP[i] + rho_eq * rp
            wP[i] += wp
            f += (lamP[i] + 0.5 * rho_eq * rp) * rp
        h_list = []
        wf = [0.0] * nb
        g_ang = [0.0] * n
        idx = 0

        def push(h, kind=None, j=None, coef=1.0, bus_i=None, bus_j=None):
            nonlocal f, idx
            mul = mu[idx]
            t = mul + rho * h
            if t <= 0.0:
                f += -0.5 * mul * mul / rho
            else:
                f += (t * t - mul * mul) / (2.0 * rho)
                w = t * coef
                if kind == "p":
                    wP[j] += w
                elif kind == "flow":
                    wf[j] += w
                elif kind == "ang":
                    g_ang[bus_i] += w
                    g_ang[bus_j] -= w
            h_list.append(h)
            idx += 1

        for bus in net.gen_buses:
            pb = pb_at[bus]
            push(pb - (net.PB_HI[bus] - m), "p", bus, 1.0)
            push((net.PB_LO[bus] + m) - pb, "p", bus, -1.0)
        for l, (i, j, bdc, shift, rate, amin, amax, ha) in enumerate(dcb):
            if rate > 0.0:
                push(p[l] - (rate - m), "flow", l, 1.0)
                push(-p[l] - (rate - m), "flow", l, -1.0)
            else:
                push(-1e6)
                push(-1e6)
            if ha:
                d = theta[i] - theta[j]
                push(d - amax, "ang", None, 1.0, i, j)
                push(amin - d, "ang", None, -1.0, i, j)
            else:
                push(-1e6)
                push(-1e6)
        info = {"h": h_list, "cost": cost, "p": p, "pout": pout,
                "pb_at": pb_at, "eq": eq_res}
        if not need_grad:
            return f, None, info
        g = g_ang
        for l, (i, j, bdc, shift, rate, amin, amax, ha) in enumerate(dcb):
            wgt = (wP[i] - wP[j] + wf[l]) * bdc
            g[i] += wgt
            g[j] -= wgt
        for r in net.refs:
            g[r] = 0.0
        return f, g, info

    theta = [0.0] * n
    for r in net.refs:
        theta[r] = 0.0
    for it in range(max(max(outer, 1), 1)):
        if deadline is not None and time.time() > deadline:
            break
        theta, f, g, info = lbfgs(
            lambda xx, need: evaluate(xx, need), theta,
            max_iter=inner, tol=1e-11,
            pinned=list(net.refs), clip_count=0,
        )
        if verbose:
            print("    DC AL %d rho=%.2g f=%.4g maxg=%.3e maxeq=%.3e maxh=%.3e cost=%.3e"
                  % (it, rho, f, max(abs(v) for v in g),
                     max([abs(r) for _, r in info["eq"]] + [0.0]),
                     max(info["h"] + [0.0]), info["cost"]), flush=True)
        h = info["h"]
        for k in range(n_ineq):
            mu[k] = max(0.0, mu[k] + rho * h[k])
        for i, rp in info["eq"]:
            lamP[i] += rho_eq * rp
        if it >= outer - 1:
            break
        rho = min(rho * rho_growth, rho_max)
        rho_eq = min(rho_eq * rho_growth, rho_max)
    p, pout = flows(theta)
    pg_bus = {}
    for bus in net.gen_buses:
        pg_bus[bus] = pout[bus] + net.PD[bus] + net.GS[bus]
    return {"theta": theta, "pg_bus": pg_bus, "p": p,
            "h": info["h"], "mu": mu, "cost": info["cost"],
            "eq": info.get("eq", []), "evaluate": evaluate}


def _newton_power_flow(net: Network, pg_bus: Dict[int, float],
                       qg_fixed: Dict[int, float], bus_type: List[str],
                       Vm: List[float], Va: List[float],
                       max_iter: int = 20, tol: float = 1e-9,
                       deadline: Optional[float] = None):
    """Newton-Raphson AC power flow for given P injections and bus types.

    ``bus_type[i]`` is ``'ref'``, ``'PV'`` or ``'PQ'``.  P is fixed at every
    non-reference bus (generator buses included), Q is fixed at PQ buses.
    Returns ``(converged, Vm, Va)``; Vm/Va are copied, never mutated in place.
    """
    n = net.n
    Vm = list(Vm)
    Va = list(Va)
    refs = {i for i in range(n) if bus_type[i] == "ref"}
    PQ = [i for i in range(n) if bus_type[i] == "PQ"]
    PQ = [i for i in range(n) if bus_type[i] == "PQ"]
    non_ref = [i for i in range(n) if i not in refs]
    p_row = [-1] * n
    for k, i in enumerate(non_ref):
        p_row[i] = k
    q_row = [-1] * n
    for k, i in enumerate(PQ):
        q_row[i] = len(non_ref) + k
    va_col = [-1] * n
    for k, i in enumerate(non_ref):
        va_col[i] = k
    vm_col = [-1] * n
    for k, i in enumerate(PQ):
        vm_col[i] = len(non_ref) + k
    N = len(non_ref) + len(PQ)
    if N == 0:
        return True, Vm, Va
    for _it in range(max_iter):
        if deadline is not None and time.time() > deadline:
            return False, Vm, Va
        st = net.evaluate(Vm, Va)
        Pout, Qout = st["Pout"], st["Qout"]
        mis = [0.0] * N
        for k, i in enumerate(non_ref):
            v2 = Vm[i] * Vm[i]
            mis[k] = (pg_bus.get(i, 0.0) - net.PD[i]
                      - net.GS[i] * v2 - Pout[i])
        for k, i in enumerate(PQ):
            v2 = Vm[i] * Vm[i]
            mis[len(non_ref) + k] = (qg_fixed.get(i, 0.0) - net.QD[i]
                                     + net.BS[i] * v2 - Qout[i])
        mx = max(abs(v) for v in mis)
        if mx < tol:
            return True, Vm, Va
        A = [[0.0] * N for _ in range(N)]
        cos, sin = math.cos, math.sin

        def add(row_bus, q_eq, deriv, var_bus, vm_var):
            r = q_row[row_bus] if q_eq else p_row[row_bus]
            if r < 0:
                return
            c = vm_col[var_bus] if vm_var else va_col[var_bus]
            if c < 0:
                return
            A[r][c] -= deriv

        for br in net.br:
            i, j, g, b_, bc, k1, k2, shift, rate, amin, amax, ha = br
            vmi, vmj = Vm[i], Vm[j]
            d = Va[i] - Va[j] - shift
            c_ = cos(d)
            s_ = sin(d)
            u = vmi * vmj * k1
            dPij_dVai = -u * (-g * s_ + b_ * c_)
            dPij_dVaj = -dPij_dVai
            dPij_dVmi = 2.0 * g * vmi * k2 - vmj * k1 * (g * c_ + b_ * s_)
            dPij_dVmj = -vmi * k1 * (g * c_ + b_ * s_)
            dQij_dVai = -u * (g * c_ + b_ * s_)
            dQij_dVaj = -dQij_dVai
            dQij_dVmi = (-2.0 * (b_ + 0.5 * bc) * vmi * k2
                          - vmj * k1 * (g * s_ - b_ * c_))
            dQij_dVmj = -vmi * k1 * (g * s_ - b_ * c_)
            dPji_dVai = u * (g * s_ + b_ * c_)
            dPji_dVaj = -dPji_dVai
            dPji_dVmi = -vmj * k1 * (g * c_ - b_ * s_)
            dPji_dVmj = 2.0 * g * vmj - vmi * k1 * (g * c_ - b_ * s_)
            dQji_dVai = u * (g * c_ - b_ * s_)
            dQji_dVaj = -dQji_dVai
            dQji_dVmi = vmj * k1 * (g * s_ + b_ * c_)
            dQji_dVmj = (-2.0 * (b_ + 0.5 * bc) * vmj
                          + vmi * k1 * (g * s_ + b_ * c_))
            add(i, False, dPij_dVai, i, False)
            add(i, False, dPij_dVaj, j, False)
            add(i, False, dPij_dVmi, i, True)
            add(i, False, dPij_dVmj, j, True)
            add(i, True, dQij_dVai, i, False)
            add(i, True, dQij_dVaj, j, False)
            add(i, True, dQij_dVmi, i, True)
            add(i, True, dQij_dVmj, j, True)
            add(j, False, dPji_dVai, i, False)
            add(j, False, dPji_dVaj, j, False)
            add(j, False, dPji_dVmi, i, True)
            add(j, False, dPji_dVmj, j, True)
            add(j, True, dQji_dVai, i, False)
            add(j, True, dQji_dVaj, j, False)
            add(j, True, dQji_dVmi, i, True)
            add(j, True, dQji_dVmj, j, True)
        for i in PQ:
            c = vm_col[i]
            if p_row[i] >= 0:
                A[p_row[i]][c] -= 2.0 * net.GS[i] * Vm[i]
            if q_row[i] >= 0:
                A[q_row[i]][c] += 2.0 * net.BS[i] * Vm[i]
        sol = _dense_solve(A, [-v for v in mis])
        if sol is None:
            return False, Vm, Va
        maxstep = max(abs(v) for v in sol)
        scale = 1.0
        if maxstep > 0.5:
            scale = 0.5 / maxstep
        for k, i in enumerate(non_ref):
            Va[i] += scale * sol[k]
        for k, i in enumerate(PQ):
            Vm[i] += scale * sol[len(non_ref) + k]
            if Vm[i] < 0.05:
                Vm[i] = 0.05
            elif Vm[i] > 3.0:
                Vm[i] = 3.0
    return False, Vm, Va


def _ac_power_flow(net: Network, pg_bus: Dict[int, float],
                   vm_setpoints: Dict[int, float],
                   Vm0: Optional[Sequence[float]] = None,
                   Va0: Optional[Sequence[float]] = None,
                   max_outer: int = 5,
                   deadline: Optional[float] = None):
    """Project a dispatch to a feasible AC power flow (PV<->PQ Q switching).

    Returns ``(Vm, Va)` or ``None`` if Newton cannot converge.  Generator
    reactive limits are enforced by switching a PV bus to PQ at its Q bound
    and re-solving, exactly as in a standard power-flow engine.
    """
    n = net.n
    refs = set(net.refs)
    bus_type = ["PQ"] * n
    for r in refs:
        bus_type[r] = "ref"
    for bus in net.gen_buses:
        if bus not in refs:
            bus_type[bus] = "PV"
    Vm = list(Vm0) if Vm0 is not None else [1.0] * n
    Va = list(Va0) if Va0 is not None else [0.0] * n
    for i in range(n):
        lo, hi = net.VMIN[i], net.VMAX[i]
        if bus_type[i] in ("PV", "ref"):
            vm = vm_setpoints.get(i, Vm[i] if Vm0 is not None else 1.0)
            if math.isfinite(lo) and math.isfinite(hi) and lo < hi:
                vm = min(max(vm, lo + 1e-4), hi - 1e-4)
            Vm[i] = vm
        elif not (0.2 < Vm[i] < 2.0):
            Vm[i] = 1.0
    qg_fixed: Dict[int, float] = {}
    converged = False
    for _outer in range(max_outer):
        if deadline is not None and time.time() > deadline:
            return None
        ok, Vm2, Va2 = _newton_power_flow(
            net, pg_bus, qg_fixed, bus_type, Vm, Va, max_iter=20, tol=1e-9,
            deadline=deadline)
        if not ok:
            return None
        Vm, Va = Vm2, Va2
        st = net.evaluate(Vm, Va)
        changed = 0
        for bus in net.gen_buses:
            if bus_type[bus] != "PV":
                continue
            v2 = Vm[bus] * Vm[bus]
            qb = st["Qout"][bus] + net.QD[bus] - net.BS[bus] * v2
            if qb > net.QB_HI[bus] + 1e-8:
                bus_type[bus] = "PQ"
                qg_fixed[bus] = net.QB_HI[bus]
                changed += 1
            elif qb < net.QB_LO[bus] - 1e-8:
                bus_type[bus] = "PQ"
                qg_fixed[bus] = net.QB_LO[bus]
                changed += 1
        if changed == 0:
            converged = True
            break
    if not converged:
        return None
    return Vm, Va


def _warm_start_ac(net: Network, rho0: float, verbose: bool = False,
                   deadline: Optional[float] = None):
    """DC-OPF dispatch -> Newton PF projection -> an AC starting point.

    Returns ``(x, Pg, Qg)`` or ``None``.  ``x`` is the usual reduced-space
    vector ``Vm + Va``; the point is not necessarily feasible to every limit
    (branch ratings and voltage band are checked by the caller and repaired by
    the AC solve), but its active dispatch is near the economic optimum so the
    AC solver does not have to discover it through a stiff penalty.

    The whole warm start is bounded by ``deadline`` (or 90 s when no deadline
    is supplied): each Newton power-flow solve is a dense 500-1000 row solve in
    pure Python (seconds on a 300-bus case), so trying every start/setpoint
    combination without a cap can burn the entire time budget before the AL
    even begins.
    """
    now = time.time()
    if deadline is not None and now > deadline:
        return None
    if deadline is not None:
        warm_end = min(deadline, now + max(20.0, 0.35 * (deadline - now)))
    else:
        warm_end = now + 90.0
    dres = _dc_opf(net, deadline=warm_end)
    if dres is None or time.time() > warm_end:
        return None
    n = net.n
    pg_bus = dict(dres["pg_bus"])
    for bus in net.gen_buses:
        pg_bus[bus] = min(max(pg_bus[bus], net.PB_LO[bus]), net.PB_HI[bus])

    xd = initial_point(net, "data")
    xm = initial_point(net, "mid")
    starts = [xd, xm]

    best_warm = None
    best_score = None

    def evaluate_candidate(Vm, Va):
        st = net.evaluate(Vm, Va)
        Pg = [0.0] * net.ng
        Qg = [0.0] * net.ng
        for bus in net.gen_buses:
            ks = net.gen_at_bus[bus]
            v2 = Vm[bus] * Vm[bus]
            pb = st["Pout"][bus] + net.PD[bus] + net.GS[bus] * v2
            qb = st["Qout"][bus] + net.QD[bus] - net.BS[bus] * v2
            pvals, _ = net.split_pg(bus, pb)
            qvals = net.split_qg(bus, qb)
            for k, pv in zip(ks, pvals):
                Pg[k] = pv
            for k, qv in zip(ks, qvals):
                Qg[k] = qv
        vviol = 0.0
        for i in range(n):
            vviol = max(vviol, Vm[i] - net.VMAX[i], net.VMIN[i] - Vm[i])
        ov = 0.0
        for l, br in enumerate(net.br):
            rate = br[8]
            if rate <= 0.0:
                continue
            s_m = max(math.hypot(st["Pij"][l], st["Qij"][l]),
                      math.hypot(st["Pji"][l], st["Qji"][l]))
            ov = max(ov, s_m - rate)
        score = max(0.0, vviol) + max(0.0, ov)
        return score, (Vm + Va, Pg, Qg)

    for start in starts:
        if time.time() > warm_end:
            break
        Vm0 = start[:n]
        Va0 = start[n:]
        setpoint_modes = [
            {b: Vm0[b] for b in net.gen_buses},
            {b: 0.5 * (net.VMIN[b] + net.VMAX[b]) for b in net.gen_buses},
        ]
        for vm_set in setpoint_modes:
            if time.time() > warm_end:
                break
            pg_try = dict(pg_bus)
            vmi = list(Vm0)
            vai = list(Va0)
            good_point = None
            for _adjust in range(2):
                if time.time() > warm_end:
                    break
                out = _ac_power_flow(net, pg_try, vm_set, vmi, vai,
                                     deadline=warm_end)
                if out is None:
                    break
                Vm, Va = out
                st = net.evaluate(Vm, Va)
                bad = False
                for bus in net.gen_buses:
                    v2 = Vm[bus] * Vm[bus]
                    pb = st["Pout"][bus] + net.PD[bus] + net.GS[bus] * v2
                    if pb > net.PB_HI[bus] + 1e-5 or pb < net.PB_LO[bus] - 1e-5:
                        bad = True
                        break
                if not bad:
                    good_point = (Vm, Va, st)
                    break
                # the reference bus absorbs the AC losses; if it lands outside
                # its box, redistribute that mismatch over the other units
                ref = net.refs[0] if net.refs else net.gen_buses[0]
                v2 = Vm[ref] * Vm[ref]
                pb_ref = st["Pout"][ref] + net.PD[ref] + net.GS[ref] * v2
                target = min(max(pb_ref, net.PB_LO[ref]), net.PB_HI[ref])
                delta = pb_ref - target
                others = [b for b in net.gen_buses if b != ref]
                if not others:
                    break
                moved = 0.0
                for bus in others:
                    v2b = Vm[bus] * Vm[bus]
                    pb = st["Pout"][bus] + net.PD[bus] + net.GS[bus] * v2b
                    room = (net.PB_HI[bus] - pb) if delta > 0 else (pb - net.PB_LO[bus])
                    if room <= 0:
                        continue
                    step = room if room < abs(delta - moved) else abs(delta - moved)
                    pg_try[bus] = pb + (step if delta > 0 else -step)
                    moved += step
                    if abs(moved) >= abs(delta) - 1e-12:
                        break
                if abs(moved) < 1e-9:
                    break
                vmi, vai = Vm, Va
            if good_point is not None:
                score, cand = evaluate_candidate(good_point[0], good_point[1])
                if best_score is None or score < best_score - 1e-9:
                    best_score = score
                    best_warm = cand
                if score <= 1e-5:
                    return best_warm
                if best_score is not None and best_score < 0.02:
                    break
        if best_warm is not None and best_score is not None and best_score < 0.02:
            break
    return best_warm


def _rank(res: Dict[str, object]) -> Tuple[int, float, float]:
    """Comparison key for two solves: feasible first, then cheapest.

    An infeasible point can always look cheap by breaking a bound, so the
    feasibility flag dominates and the least-violating point wins among
    infeasible ones.  "Feasible" is judged with the same tolerances a checker
    uses (see ``Objective.margin``), not with an arbitrary per-unit threshold.
    """
    margin = res.get("margin", 0.0)
    feasible = 0 if margin <= 1.0 else 1
    return (feasible, 0.0 if feasible == 0 else margin, res["cost"])


def solve_acopf(
    net: Network,
    rho0: float = 10.0,
    rho_growth: float = 2.0,
    rho_max: float = 1e4,
    outer: int = 12,
    inner: int = 500,
    init: str = "data",
    feas_first: int = 2,
    retries: bool = True,
    time_limit: Optional[float] = 600.0,
    verbose: bool = True,
    on_progress=None,
) -> Dict[str, object]:
    """Run the augmented-Lagrangian / L-BFGS loop and return the best point.

    Several starts are tried and the cheapest *feasible* point wins, because one
    start on a non-convex problem can land in a poor local optimum or stall
    against a bound.  ``time_limit`` (seconds) bounds the whole call and the
    best point found so far is always returned, so a long solve can be cut
    short without losing the report.

    ``on_progress(report)`` is called whenever a better point is found (and once
    with the starting point).  Pass a callback that writes the report to disk
    so a valid ``report.json`` exists within seconds even if the solve is later
    interrupted or times out.
    """
    t_start = time.time()
    t_end = None if not time_limit or time_limit <= 0 else t_start + float(time_limit)
    # Only forward a report to the callback when it beats the best one already
    # emitted (feasible first, then margin, then cost), so a later start that
    # begins from a worse point cannot overwrite a good report on disk.
    emitted = [None]

    def guarded(report: Dict[str, object]) -> None:
        fc = report.get("feasibility_check", {})
        margin = feasibility_margins(dict(fc, **gen_bound_violations(net, report)))
        cost = float(report.get("summary", {}).get("total_cost_per_hour", 0.0))
        key = (0 if margin <= 1.0 else 1,
               0.0 if margin <= 1.0 else margin, cost)
        if emitted[0] is None or key < emitted[0]:
            emitted[0] = key
            if on_progress is not None:
                on_progress(report)

    starts = [init]
    if retries:
        # a second basin on a non-convex problem: ``flat`` is a good partner for
        # ``data`` on most cases, but tight-voltage cases (VMAX - VMIN < 0.2)
        # often need a third start at the midpoint of the voltage band so that
        # neither bound is active on the first iterate
        starts.append("flat" if init != "flat" else "data")
        tight = any(
            math.isfinite(net.VMIN[i]) and math.isfinite(net.VMAX[i])
            and (net.VMAX[i] - net.VMIN[i]) < 0.2
            for i in range(net.n)
        )
        if tight and "mid" not in starts:
            starts.append("mid")

    best = None
    # Try the DC-OPF -> Newton AC power-flow warm start first: it lands near
    # the economic dispatch, which matters on large tight cases where the pure
    # penalty path can settle into a high-cost local optimum.  The warm start
    # itself is time-bounded inside _warm_start_ac.
    if t_end is None or time.time() < t_end:
        warm = _warm_start_ac(net, rho0, verbose, t_end)
        if warm is not None:
            xw, _pgw, _qgw = warm
            if verbose:
                print("  warm start: DC-OPF + Newton AC power-flow projection", flush=True)
            wres = _solve_once(
                net, rho0, rho_growth, rho_max, outer, inner, init, verbose,
                feas_first=0, deadline=t_end, x0=xw, on_progress=guarded,
            )
            best = wres
    for st in starts:
        if best is not None and best.get("settled") and best.get("margin", 1e9) <= 1.0:
            # Already converged to a feasible, cost-settled point: another
            # start would mostly burn budget and cannot improve the file that
            # is already on disk (the callback keeps the better point anyway).
            if verbose:
                print("  best point already feasible and cost settled; skipping extra starts",
                      flush=True)
            break
        if (best is not None and best.get("margin", 1e9) <= 1.0
                and t_end is not None
                and (t_end - time.time()) < 0.35 * max(1.0, t_end - t_start)):
            if verbose:
                print("  feasible point already found and less than a third of the"
                      " budget remains; skipping extra starts", flush=True)
            break
        if t_end is not None and time.time() > t_end and best is not None:
            if verbose:
                print("  time limit reached; keeping the best point so far", flush=True)
            break
        res = _solve_once(net, rho0, rho_growth, rho_max, outer, inner, st, verbose,
                          feas_first, deadline=t_end, on_progress=guarded)
        if verbose and len(starts) > 1:
            print("  start %-4s: cost %.6e  max_viol %.2e  %s"
                  % (st, res["cost"], res["max_violation"],
                     "feasible" if res["margin"] <= 1.0 else "INFEASIBLE"),
                  flush=True)
        if best is None or _rank(res) < _rank(best):
            best = res

    # One refinement pass from the winning point: same problem, same
    # multipliers, tighter inner tolerance.  Cheap, and it is what turns a
    # "converged to 1e-4" answer into a clean optimum.
    if (best["margin"] > 1.0 or not best.get("converged", False)) and not (
        best.get("settled") and best.get("margin", 1e9) <= 1.0
    ) and (t_end is None or time.time() < t_end):
        if verbose:
            print("  refinement pass from the best point (margin %.2f)" % best["margin"],
                  flush=True)
        ref = _solve_once(net, best["rho"], rho_growth, rho_max, max(outer // 2, 3),
                          max(int(inner * 1.5), inner + 100), "data", verbose,
                          feas_first=0, deadline=t_end, x0=best.get("x"),
                          objective=best.get("objective"), on_progress=guarded)
        if _rank(ref) < _rank(best):
            best = ref
    return best


def _solve_once(
    net: Network,
    rho0: float,
    rho_growth: float,
    rho_max: float,
    outer: int,
    inner: int,
    init: str,
    verbose: bool,
    feas_first: int = 0,
    deadline: Optional[float] = None,
    x0: Optional[Sequence[float]] = None,
    objective: Optional[Objective] = None,
    on_progress=None,
) -> Dict[str, object]:
    feas_first = min(feas_first, max(outer - 1, 0))
    obj = objective if objective is not None else Objective(net, rho=rho0)
    obj.rho = max(obj.rho, rho0)
    obj.cost_weight = 0.0 if feas_first > 0 else 1.0
    x = list(x0) if x0 is not None else initial_point(net, init)
    t0 = time.time()
    outer = max(outer, 1)
    prev_cost = None
    best = None  # (key, x, cost, viol)
    settled_flag = False

    # Hold back part of the wall-clock budget for the final feasibility
    # restoration / voltage-clamp polish: hitting the deadline right after the
    # last AL iteration leaves a nearly-feasible point on disk instead of a
    # clean one, and the restoration pass is cheap (a few hundred scaled
    # L-BFGS iterations).
    main_end = deadline
    if deadline is not None:
        budget = max(0.0, deadline - t0)
        reserve = min(60.0, max(10.0, 0.2 * budget))
        main_end = deadline - reserve if budget > reserve else t0
        if main_end <= t0:
            main_end = deadline

    def make_report(info: Dict[str, object]) -> Dict[str, object]:
        Vm = list(info["Vm"])
        Va = list(info["Va"])
        Pg = list(info["Pg"])
        Qg = list(info["Qg"])
        rep = net.report(Vm, Va, solver_status="optimal", Pg=Pg, Qg=Qg)
        margin = feasibility_margins(dict(rep["feasibility_check"],
                                          **gen_bound_violations(net, rep)))
        rep["summary"]["solver_status"] = "optimal" if margin <= STATUS_MARGIN_TOL else "suboptimal"
        return rep

    def emit(info: Dict[str, object]) -> None:
        if on_progress is None:
            return
        try:
            on_progress(make_report(info))
        except Exception:
            pass

    def record(should_emit: bool = False) -> None:
        nonlocal best
        _, _, iinfo = obj.evaluate(x, False)
        viol = obj.max_violation(iinfo)
        margin = obj.feasibility_margin(iinfo)
        key = (0 if margin <= 1.0 else 1, 0.0 if margin <= 1.0 else margin, iinfo["cost"])
        if best is None or key < best[0]:
            best = (key, list(x), iinfo["cost"], viol)
            if should_emit:
                emit(iinfo)

    # the starting point itself is a valid (if often infeasible) answer; keep
    # it in the running best so a polished warm start cannot be lost if the
    # very first L-BFGS inner iteration moves away from it
    record(should_emit=True)

    # ``outer`` is the *minimum* number of iterations.  The loop keeps going,
    # within the time budget, until the point is feasible (within the tolerances
    # a checker uses) and the cost has stopped moving.
    max_outer = max(outer, 25)
    for it in range(max_outer):
        # (settled_flag is set below when the loop stops on a converged,
        # feasible point; additional starts are then skipped by solve_acopf)
        if main_end is not None and time.time() > main_end:
            break
        obj.cost_weight = 0.0 if it < feas_first else 1.0
        tol = 1e-8 if obj.cost_weight == 0.0 else 1e-9
        x, f, g, info = lbfgs_scaled(obj, x, max_iter=inner, tol=tol,
                                     deadline=main_end)
        viol = obj.max_violation(info)
        if verbose:
            print(
                "  AL %d  rho=%-8.3g  cost=%.6e  max_viol=%.3e  margin=%.2f  (%.1fs)%s"
                % (it, obj.rho, info["cost"], viol,
                   obj.feasibility_margin(info), time.time() - t0,
                   "  [feasibility only]" if obj.cost_weight == 0.0 else ""),
                flush=True,
            )
        record(should_emit=True)
        cost_now = info["cost"]
        settled = (
            prev_cost is not None
            and abs(cost_now - prev_cost) <= 1e-6 * max(1.0, abs(cost_now))
        )
        prev_cost = cost_now
        # Stop only when the point is feasible *and* the cost has stopped
        # moving: stopping at the first feasible iterate leaves the multipliers
        # (and therefore the cost) short of their converged values.
        if obj.cost_weight != 0.0 and obj.feasibility_margin(info) <= 1.0 and settled and it >= 2:
            settled_flag = True
            break
        if main_end is not None and time.time() > main_end:
            break
        obj.update_multipliers(info)
        obj.rho = min(obj.rho * rho_growth, rho_max)
        obj.rho_eq = min(obj.rho_eq * rho_growth, rho_max)

    if obj.cost_weight != 0.0:
        # a final multiplier refresh: with the multipliers in place the
        # augmented Lagrangian is exact, which removes the penalty bias from
        # the cost as well as cleaning up feasibility
        obj.update_multipliers(info)
    if obj.feasibility_margin(info) > 1.0 and (deadline is None or time.time() < deadline):
        # Still outside a bound after the schedule: restore feasibility first
        # (cost term off, a heavy penalty) with the diagonal-scaled inner solve.
        # This is cheap and reliable -- the scaled penalty subproblem typically
        # drives the margin from ~1e2 to < 1 in a few hundred iterations -- and
        # it is what turns a nearly-feasible point into a clean one.
        saved = (obj.cost_weight, obj.rho, obj.rho_eq)
        restore_rho = max(rho_max, 1e6)
        obj.cost_weight, obj.rho, obj.rho_eq = 0.0, restore_rho, restore_rho
        x, f, g, info = lbfgs_scaled(obj, x, max_iter=max(600, 2 * inner),
                                     tol=1e-11, deadline=deadline)
        record(should_emit=True)
        if obj.feasibility_margin(info) <= 1.0 and (deadline is None or time.time() < deadline):
            # Only let the cost move again if it stays feasible; keep whichever
            # feasible point is cheaper.
            obj.cost_weight = 1.0
            x2, f2, g2, info2 = lbfgs_scaled(obj, x, max_iter=max(100, inner // 3),
                                             tol=1e-10, deadline=deadline)
            if (obj.feasibility_margin(info2) <= 1.0
                    and info2["cost"] < info["cost"]):
                x, info = x2, info2
                record(should_emit=True)
        obj.cost_weight, obj.rho, obj.rho_eq = saved

    # Voltage-clamp polish.  The augmented Lagrangian lets voltages drift a
    # hair outside [VMIN, VMAX] when the penalty weight is bounded by
    # ``rho_max``: the same drift that makes the dispatch look slightly
    # cheaper than any feasible point (relaxing a binding voltage bound frees
    # reactive power to under-supply, which lets cheaper active units carry
    # more load).  Hard-project the voltages into the box and let the AL
    # re-settle the angles and the Q split, so the reported cost reflects a
    # point every checker will accept as AC-feasible even if that costs more.
    if obj.feasibility_margin(info) > 1.0 and (deadline is None or time.time() < deadline):
        margin_before = obj.feasibility_margin(info)
        cost_before = info["cost"]
        xp = list(x)
        clip = 1e-7  # inside the band by a rounding-safe sliver
        for i in range(net.n):
            lo, hi = net.VMIN[i] + clip, net.VMAX[i] - clip
            if xp[i] < lo:
                xp[i] = lo
            elif xp[i] > hi:
                xp[i] = hi
        saved = (obj.cost_weight, obj.rho, obj.rho_eq)
        # Re-settle balance from the clamped profile with feasibility first.
        # The variables stay free (only the reference angles are pinned): fixing
        # every |V| would make the Q balance at non-generator buses impossible.
        # The voltage penalties still hold the clamp if any bus tries to leave
        # the band; the point of starting there is to pick the feasible branch.
        obj.cost_weight, obj.rho, obj.rho_eq = 0.0, rho_max, rho_max
        xp, f, g, info_p = lbfgs_scaled(obj, xp, max_iter=max(250, inner), tol=1e-11, deadline=deadline)
        # then let cost move on that feasible branch
        obj.cost_weight = 1.0
        if deadline is None or time.time() < deadline:
            xp, f, g, info_p = lbfgs_scaled(obj, xp, max_iter=max(150, inner // 2), tol=1e-11, deadline=deadline)
        obj.cost_weight, obj.rho, obj.rho_eq = saved
        margin_after = obj.feasibility_margin(info_p)
        # Accept the polished point when it ranks better than what we had
        # (feasible beats infeasible; among feasible points the cheaper wins).
        key_before = (0 if margin_before <= 1.0 else 1,
                      0.0 if margin_before <= 1.0 else margin_before, cost_before)
        key_after = (0 if margin_after <= 1.0 else 1,
                     0.0 if margin_after <= 1.0 else margin_after, info_p["cost"])
        if key_after < key_before:
            x = xp
            info = info_p
        record(should_emit=True)

    # The last iterate is not necessarily the best one the outer loop saw (the
    # rho schedule makes it oscillate), and a half-finished solve is worth far
    # more as a feasible point than as a cheap infeasible one.  Compare with
    # the same key space that ``record`` used (feasible first, then margin,
    # then cost).
    margin_cur = obj.feasibility_margin(info)
    cur_key = (0 if margin_cur <= 1.0 else 1,
               0.0 if margin_cur <= 1.0 else margin_cur, info["cost"])
    if cur_key > best[0]:
        x = best[1]
    f, g, info = obj.evaluate(x, True)
    viol = obj.max_violation(info)
    Vm = list(info["Vm"])
    Va = list(info["Va"])
    Pg = list(info["Pg"])
    Qg = list(info["Qg"])
    report = net.report(Vm, Va, solver_status="optimal", Pg=Pg, Qg=Qg)
    margin = feasibility_margins(dict(report["feasibility_check"],
                                      **gen_bound_violations(net, report)))
    status = "optimal" if margin <= STATUS_MARGIN_TOL else "suboptimal"
    if margin > 1.0 and verbose:
        print("  warning: a constraint is violated by %.1fx the checker tolerance"
              " (not a clean optimum)" % margin, flush=True)
    report["summary"]["solver_status"] = status
    return {
        "report": report,
        "Vm": Vm,
        "Va": Va,
        "Pg": Pg,
        "Qg": Qg,
        "cost": report["summary"]["total_cost_per_hour"],
        "max_violation": viol,
        "margin": feasibility_margins(dict(report["feasibility_check"],
                                          **gen_bound_violations(net, report))),
        "iterations": outer,
        "rho": obj.rho,
        "x": x,
        "converged": feasibility_margins(dict(report["feasibility_check"],
                                             **gen_bound_violations(net, report))) <= 1e-2,
        "settled": settled_flag,
        "objective": obj,
    }


# ---------------------------------------------------------------------------
# Diagnostics
# ---------------------------------------------------------------------------


def economic_dispatch_lower_bound(net: Network) -> float:
    """Cost of the cheapest network-free dispatch: a *lower* bound on any AC cost.

    Every feasible operating point must generate at least the load plus the
    shunt consumption, and ``Network.dispatch_total`` is the exact cheapest way
    to serve a given total, so anything the network does (losses, congestion)
    can only push the cost up.

    Consequence for judging a solve: a cost far above this bound is *not*
    evidence of a bad solution -- on a congested case the true optimum can sit
    tens of percent above it -- but a cost *below* it is proof that the reported
    point is not a feasible dispatch.  (Sorting units by ``c1`` and filling them
    in that order, the obvious shortcut, is not a bound at all when the cost
    polynomials are quadratic: a unit with a higher ``c1`` but a flat curve can
    be cheaper at the margin, which makes that number *higher* than the true
    minimum and can flag a perfectly good solve as "cheap".)
    """
    total = sum(net.PD)
    total += sum(max(net.GS[i], 0.0) * max(net.VMIN[i], 0.0) ** 2 for i in range(net.n))
    if total <= 0:
        return 0.0
    return net.cost_of_pg(net.dispatch_total(total))


# A point is reported as "optimal" only when every constraint group is inside
# the checker tolerances used by feasibility_margins (margin <= 1); anything
# further off is flagged "suboptimal" so the report never overstates quality.
STATUS_MARGIN_TOL = 1.0


def feasibility_margins(viol: Dict[str, float]) -> float:
    """Worst violation expressed as a multiple of the tolerance a checker uses.

    Returns <= 1 when every group of constraints is satisfied to that
    tolerance, and names the offender when it is not; keeping the tolerances in
    one place is what stops the solver from calling a point "optimal" that a
    checker will reject.
    """
    return max(
        float(viol.get("max_p_mismatch_MW", 0.0)) / 1e-3,
        float(viol.get("max_q_mismatch_MVAr", 0.0)) / 1e-3,
        float(viol.get("max_voltage_violation_pu", 0.0)) / 1e-6,
        float(viol.get("max_branch_overload_MVA", 0.0)) / 1e-3,
        float(viol.get("max_gen_p_violation_MW", 0.0)) / 1e-4,
        float(viol.get("max_gen_q_violation_MVAr", 0.0)) / 1e-2,
    )


def gen_bound_violations(net: Network, report: Dict[str, object]) -> Dict[str, float]:
    """Worst P/Q bound violation (MW / MVAr) in a report's own generator list.

    ``feasibility_check`` covers the nodal balance, the voltage band and the
    branch ratings; the generator boxes are the fourth group of constraints, and
    the one most likely to be quietly broken -- a unit a fraction of a MW above
    PMAX still buys a cheaper looking dispatch.  Check it explicitly:
    ``max_p_violation_MW`` and ``max_q_violation_MVAr`` must both be 0.
    """
    worst_p = 0.0
    worst_q = 0.0
    for row in report.get("generators") or []:
        p = float(row.get("pg_MW", 0.0))
        q = float(row.get("qg_MVAr", 0.0))
        worst_p = max(worst_p, p - float(row.get("pmax_MW", 1e18)),
                      float(row.get("pmin_MW", -1e18)) - p)
        worst_q = max(worst_q, q - float(row.get("qmax_MVAr", 1e18)),
                      float(row.get("qmin_MVAr", -1e18)) - q)
    return {"max_p_violation_MW": max(0.0, worst_p),
            "max_q_violation_MVAr": max(0.0, worst_q)}


def worst_constraint_offenders(net: Network, report: Dict[str, object],
                               top: int = 5) -> List[str]:
    """Short human-readable list of the worst violated buses / branches / units.

    "V violation 4e-3 pu" tells you the solve is infeasible but not *where*;
    on a few hundred buses that is the difference between a two-minute fix and
    an hour of guessing.  Returns strings like ``bus 42 vm_pu=1.064 (vmax 1.06)``
    sorted worst first (empty when the report is feasible).
    """
    offenders: List[Tuple[float, str]] = []
    for row in report.get("buses") or []:
        vm = float(row.get("vm_pu", 0.0))
        lo = float(row.get("vmin_pu", -1e18))
        hi = float(row.get("vmax_pu", 1e18))
        v = max(vm - hi, lo - vm)
        if v > 1e-9:
            offenders.append((v, "bus %s vm_pu=%.6g outside [%.6g, %.6g]"
                              % (row.get("id"), vm, lo, hi)))
    for row in report.get("generators") or []:
        p = float(row.get("pg_MW", 0.0))
        q = float(row.get("qg_MVAr", 0.0))
        vp = max(p - float(row.get("pmax_MW", 1e18)),
                 float(row.get("pmin_MW", -1e18)) - p)
        vq = max(q - float(row.get("qmax_MVAr", 1e18)),
                 float(row.get("qmin_MVAr", -1e18)) - q)
        if vp > 1e-6:
            offenders.append((vp / 100.0, "generator %s pg_MW=%.6g outside [%.6g, %.6g]"
                              % (row.get("id"), p, row.get("pmin_MW"), row.get("pmax_MW"))))
        if vq > 1e-6:
            offenders.append((vq / 100.0, "generator %s qg_MVAr=%.6g outside [%.6g, %.6g]"
                              % (row.get("id"), q, row.get("qmin_MVAr"), row.get("qmax_MVAr"))))
    try:
        Vm = [float(b["vm_pu"]) for b in report["buses"]]
        Va = [_deg2rad(float(b["va_deg"])) for b in report["buses"]]
        st = net.evaluate(Vm, Va)
        for l, br in enumerate(net.br):
            i, j, g, b_, bc, k1, k2, shift, rate, amin, amax, has_ang = br
            if rate <= 0.0:
                continue
            s = max(math.hypot(st["Pij"][l], st["Qij"][l]),
                    math.hypot(st["Pji"][l], st["Qji"][l]))
            over = (s - rate) * net.baseMVA
            if over > 1e-6:
                offenders.append((over / 1000.0,
                                  "branch %s->%s |S|=%.3f MVA > limit %.3f MVA"
                                  % (int(net.bus_ids[i]), int(net.bus_ids[j]),
                                     s * net.baseMVA, rate * net.baseMVA)))
    except (KeyError, TypeError, ValueError, IndexError):
        pass
    offenders.sort(key=lambda t: t[0], reverse=True)
    return [msg for _, msg in offenders[:top]]


def diagnose(net: Network, report: Dict[str, object], verbose: bool = True) -> Dict[str, float]:
    """Print/return the numbers a reviewer (or a checker) will look at.

    Everything here is derived from the report itself, so a wrong number in the
    report shows up as a wrong number here instead of being papered over.  The
    two things that decide whether the answer is acceptable are the violations
    (all four groups) and whether the solve is actually finished; the cost
    against the network-free bound only says how much the network is binding.
    """
    fc = report["feasibility_check"]
    summary = report["summary"]
    gb = gen_bound_violations(net, report)
    bound = economic_dispatch_lower_bound(net)
    cost = summary["total_cost_per_hour"]
    ratio = cost / bound if bound > 0 else float("nan")
    out = {
        "max_p_mismatch_MW": fc["max_p_mismatch_MW"],
        "max_q_mismatch_MVAr": fc["max_q_mismatch_MVAr"],
        "max_voltage_violation_pu": fc["max_voltage_violation_pu"],
        "max_branch_overload_MVA": fc["max_branch_overload_MVA"],
        "max_gen_p_violation_MW": gb["max_p_violation_MW"],
        "max_gen_q_violation_MVAr": gb["max_q_violation_MVAr"],
        "losses_MW": summary["total_losses_MW"],
        "cost": cost,
        "cost_lower_bound": bound,
        "cost_over_bound": ratio,
    }
    margin = feasibility_margins(out)
    out["feasibility_margin"] = margin
    out["feasible"] = 1.0 if margin <= 1.0 else 0.0
    if verbose:
        print("  mismatch P/Q: %.3e MW / %.3e MVAr"
              % (out["max_p_mismatch_MW"], out["max_q_mismatch_MVAr"]))
        print("  V violation: %.3e pu   branch overload: %.3e MVA"
              % (out["max_voltage_violation_pu"], out["max_branch_overload_MVA"]))
        print("  gen bound violation: P %.3e MW   Q %.3e MVAr"
              % (out["max_gen_p_violation_MW"], out["max_gen_q_violation_MVAr"]))
        print("  all constraints satisfied: %s" % ("yes" if out["feasible"] >= 1.0 else "NO"))
        print("  losses: %.3f MW   cost: %.6e   (network-free bound %.6e, ratio %.4f)"
              % (out["losses_MW"], cost, bound, ratio))
        if cost < bound - 1e-6 * max(1.0, bound):
            print("  PROBLEM: the cost is *below* the network-free lower bound, so this"
                  " dispatch cannot be feasible - fix the solve, do not report it")
        elif ratio > 1.10:
            print("  note: the ratio says the network (losses, congestion) is binding."
                  " It is a lower bound, never a target: a congested case can sit 30-50%"
                  " above it at its true optimum, so do not chase it down - judge"
                  " optimality by whether the cost stops moving.")
        if out["feasible"] < 1.0:
            worst = worst_constraint_offenders(net, report, top=5)
            if worst:
                print("  worst offenders:")
                for msg in worst:
                    print("    - " + msg)
    return out


def validate_report(report: Dict[str, object], net: Optional[Network] = None) -> List[str]:
    """Check a report dict against the common report contract.

    Returns a list of human-readable problems (empty == looks good). Covers the
    things a checker actually inspects: required keys and types, one entry per
    bus and per generator, unit sanity (MW / MVAr / degrees / pu), bounds,
    cost re-evaluated from the report itself, and a consistent balance.
    """
    problems: List[str] = []

    def need(obj, key, path):
        if not isinstance(obj, dict) or key not in obj:
            problems.append("missing %s.%s" % (path, key))
            return None
        return obj[key]

    for key in ("summary", "generators", "buses", "most_loaded_branches", "feasibility_check"):
        need(report, key, "report")
    summary = report.get("summary", {}) if isinstance(report, dict) else {}
    for key in (
        "total_cost_per_hour",
        "total_load_MW",
        "total_load_MVAr",
        "total_generation_MW",
        "total_generation_MVAr",
        "total_losses_MW",
        "solver_status",
    ):
        need(summary, key, "summary")
    if "solver_status" in summary and not isinstance(summary["solver_status"], str):
        problems.append("summary.solver_status must be a string")

    gens = report.get("generators") or []
    buses = report.get("buses") or []
    gfields = ("id", "bus", "pg_MW", "qg_MVAr", "pmin_MW", "pmax_MW", "qmin_MVAr", "qmax_MVAr")
    bfields = ("id", "vm_pu", "va_deg", "vmin_pu", "vmax_pu")
    for k, g in enumerate(gens):
        for f in gfields:
            need(g, f, "generators[%d]" % k)
        if g.get("pg_MW", 0.0) > g.get("pmax_MW", 1e18) + 1e-3:
            problems.append("generator %s P above PMAX" % g.get("id"))
        if g.get("pg_MW", 0.0) < g.get("pmin_MW", -1e18) - 1e-3:
            problems.append("generator %s P below PMIN" % g.get("id"))
        if g.get("qg_MVAr", 0.0) > g.get("qmax_MVAr", 1e18) + 1e-2:
            problems.append("generator %s Q above QMAX" % g.get("id"))
        if g.get("qg_MVAr", 0.0) < g.get("qmin_MVAr", -1e18) - 1e-2:
            problems.append("generator %s Q below QMIN" % g.get("id"))
    for k, b in enumerate(buses):
        for f in bfields:
            need(b, f, "buses[%d]" % k)
        if not (b.get("vmin_pu", 0.0) - 1e-9 <= b.get("vm_pu", 0.0) <= b.get("vmax_pu", 1e9) + 1e-9):
            problems.append("bus %s voltage outside [VMIN, VMAX]" % b.get("id"))
    if net is not None:
        if len(buses) != net.n:
            problems.append("buses has %d entries, network has %d" % (len(buses), net.n))
        if len(gens) != net.ng:
            problems.append("generators has %d entries, network has %d" % (len(gens), net.ng))
        if net.gencost:
            cost = 0.0
            for k, g in enumerate(gens):
                row = net.gencost[k] if k < len(net.gencost) else []
                c2 = float(row[4]) if len(row) > 4 else 0.0
                c1 = float(row[5]) if len(row) > 5 else 0.0
                c0 = float(row[6]) if len(row) > 6 else 0.0
                p = float(g.get("pg_MW", 0.0))
                cost += c2 * p * p + c1 * p + c0
            got = float(summary.get("total_cost_per_hour", 0.0))
            if abs(cost - got) > 1e-6 * max(1.0, abs(cost)):
                problems.append("total_cost_per_hour %.6f != %.6f re-evaluated from gencost" % (got, cost))
    fc = report.get("feasibility_check") or {}
    for key in ("max_p_mismatch_MW", "max_q_mismatch_MVAr", "max_voltage_violation_pu", "max_branch_overload_MVA"):
        v = need(fc, key, "feasibility_check")
        if v is not None and v < -1e-12:
            problems.append("feasibility_check.%s is negative (violations are clamped at 0)" % key)
    if net is not None and buses and gens and fc:
        # Recompute the violations from the report's own numbers: a stale or
        # hard-coded feasibility block is a classic way to look feasible while
        # the operating point is not, and it costs one pass to rule out.
        try:
            Vm = [float(b["vm_pu"]) for b in buses]
            Va = [_deg2rad(float(b["va_deg"])) for b in buses]
            st = net.evaluate(Vm, Va)
            Pg = [float(g["pg_MW"]) / net.baseMVA for g in gens]
            Qg = [float(g["qg_MVAr"]) / net.baseMVA for g in gens]
            Pg_bus = [0.0] * net.n
            Qg_bus = [0.0] * net.n
            for k in range(min(net.ng, len(gens))):
                if net.gen_on[k]:
                    Pg_bus[net.gen_bus[k]] += Pg[k]
                    Qg_bus[net.gen_bus[k]] += Qg[k]
            mmP = 0.0
            mmQ = 0.0
            max_v = 0.0
            for i in range(net.n):
                v2 = Vm[i] * Vm[i]
                mmP = max(mmP, abs(Pg_bus[i] - net.PD[i] - net.GS[i] * v2 - st["Pout"][i]))
                mmQ = max(mmQ, abs(Qg_bus[i] - net.QD[i] + net.BS[i] * v2 - st["Qout"][i]))
                max_v = max(max_v, Vm[i] - net.VMAX[i], net.VMIN[i] - Vm[i])
            max_over = 0.0
            for l in range(len(net.br)):
                i, j, g_, b_, bc, k1, k2, shift, rate, amin, amax, has_ang = net.br[l]
                if rate <= 0:
                    continue
                s = max(math.hypot(st["Pij"][l], st["Qij"][l]),
                        math.hypot(st["Pji"][l], st["Qji"][l]))
                max_over = max(max_over, (s - rate) * net.baseMVA)
            recomputed = {
                "max_p_mismatch_MW": mmP * net.baseMVA,
                "max_q_mismatch_MVAr": mmQ * net.baseMVA,
                "max_voltage_violation_pu": max(0.0, max_v),
                "max_branch_overload_MVA": max(0.0, max_over),
            }
            for key, value in recomputed.items():
                got = float(fc.get(key, 0.0))
                if abs(got - value) > 1e-6 * max(1.0, abs(value)):
                    problems.append(
                        "feasibility_check.%s is %.6g but the reported point gives %.6g"
                        % (key, got, value)
                    )
            if summary.get("solver_status") == "optimal":
                gb = gen_bound_violations(net, report)
                margin = feasibility_margins(dict(recomputed, **gb))
                if margin > STATUS_MARGIN_TOL:
                    problems.append(
                        "solver_status is \"optimal\" but a constraint is violated by"
                        " %.1fx the tolerance - report the real status" % margin
                    )
        except (KeyError, TypeError, ValueError, IndexError):
            problems.append("could not recompute the feasibility block from the report")
    losses = summary.get("total_losses_MW")
    gen_MW = summary.get("total_generation_MW")
    load_MW = summary.get("total_load_MW")
    if None not in (losses, gen_MW, load_MW) and abs((gen_MW - load_MW) - losses) > 1e-6 * max(1.0, abs(gen_MW)):
        problems.append("total_losses_MW != total_generation_MW - total_load_MW")
    for row in report.get("most_loaded_branches") or []:
        for f in ("from_bus", "to_bus", "loading_pct", "flow_from_MVA", "flow_to_MVA", "limit_MVA"):
            need(row, f, "most_loaded_branches[]")
    return problems


# ---------------------------------------------------------------------------
# Self-test: finite-difference gradient check + a synthetic end-to-end case
# ---------------------------------------------------------------------------


def _synthetic_case(n_bus: int = 24, seed: int = 7) -> Dict[str, object]:
    """A small meshed case with taps, shunts and limits (no external data)."""
    import random

    rnd = random.Random(seed)
    base = 100.0
    bus = []
    for i in range(1, n_bus + 1):
        # every bus carries a little load: a bus whose total lands exactly on a
        # bound is a degenerate point for the split and makes a difference
        # gradient check meaningless
        pd = rnd.uniform(6.0, 60.0) if i > 3 else rnd.uniform(4.0, 8.0)
        qd = pd * rnd.uniform(0.2, 0.35)
        gs = 0.0
        bs = 0.0
        if i % 7 == 0:
            bs = rnd.choice([-20.0, 20.0])
            gs = 2.0
        btype = 3 if i == 1 else (2 if i in (2, 3) else 1)
        bus.append([i, btype, pd, qd, gs, bs, 1, 1.0, 0.0, 138.0, 1, 1.08, 0.94])

    gen = []
    for k, b in enumerate([1, 2, 3]):
        pmax = [400.0, 250.0, 180.0][k]
        pmin = 0.0
        gen.append([b, 120.0, 20.0, 400.0, -400.0, 1.01, 100.0, 1, pmax, pmin])
    gencost = []
    for k in range(3):
        gencost.append([2, 0.0, 0.0, 3, 0.0, [22.0, 31.0, 45.0][k], 0.0])
    # a second unit on bus 2 (shared bus: the split has to be economical) and a
    # synchronous condenser next to unit 2 (PMAX == PMIN == 0: it must never be
    # dispatched with active power)
    gen.append([2, 0.0, 0.0, 120.0, -120.0, 1.02, 100.0, 1, 90.0, 0.0])
    gencost.append([2, 0.0, 0.0, 3, 0.004, 18.0, 0.0])
    gen.append([2, 0.0, 0.0, 60.0, -60.0, 1.02, 100.0, 1, 0.0, 0.0])
    gencost.append([2, 0.0, 0.0, 3, 0.0, 0.0, 0.0])

    branch = []
    # ring
    for i in range(1, n_bus + 1):
        j = i % n_bus + 1
        branch.append([i, j, 0.006, 0.05, 0.0006, 900.0, 900.0, 900.0, 0.0, 0.0, 1, -360.0, 360.0])
    # chords
    for _ in range(n_bus // 3):
        i = rnd.randint(1, n_bus)
        j = rnd.randint(1, n_bus)
        if i == j:
            continue
        branch.append([i, j, 0.01, 0.09, 0.0004, 900.0, 900.0, 900.0, 0.0, 0.0, 1, -60.0, 60.0])
    # one transformer
    branch.append([1, 4, 0.0, 0.02, 0.0, 900.0, 900.0, 900.0, 0.98, 0.0, 1, -360.0, 360.0])
    branch.append([2, 5, 0.0, 0.03, 0.0, 900.0, 900.0, 900.0, 1.02, -5.0, 1, -360.0, 360.0])

    return {
        "baseMVA": base,
        "bus": bus,
        "gen": gen,
        "branch": branch,
        "gencost": gencost,
    }


def _gradient_check(obj: Objective, x: Sequence[float], label: str, check) -> None:
    """Compare the analytic gradient with central differences, coordinate-wise.

    Run it at a *violating* point as well as a feasible one: the gradient of the
    clamped dispatch and of the balance residuals changes sign between the two,
    and a sign slip there leaves a solver that "converges" to a point nothing
    can be improved from but that is still infeasible.
    """
    f0, g0, info = obj.evaluate(x, True)
    worst = 0.0
    for idx in range(len(x)):
        if idx in obj.pinned:
            check(g0[idx] == 0.0, "%s: pinned variable %d has zero gradient" % (label, idx))
            continue
        h = 1e-7 * max(1.0, abs(x[idx]))
        xp = list(x)
        xm = list(x)
        xp[idx] += h
        xm[idx] -= h
        fp, _, _ = obj.evaluate(xp, False)
        fm, _, _ = obj.evaluate(xm, False)
        fd = (fp - fm) / (2.0 * h)
        worst = max(worst, abs(fd - g0[idx]) / max(1.0, abs(fd), abs(g0[idx])))
    check(worst < 1e-5, "%s: analytic gradient matches finite differences (%.2e)"
          % (label, worst))


def selftest(verbose: bool = True) -> int:
    ok = True

    def check(cond: bool, msg: str):
        nonlocal ok
        if verbose:
            print(("  ok   " if cond else "  FAIL ") + msg)
        if not cond:
            ok = False

    # 1) branch flow formulas agree with a complex-arithmetic reference
    net = Network(_synthetic_case())
    Vm = [1.0 + 0.01 * math.sin(3.1 * i) for i in range(net.n)]
    Va = [0.02 * math.cos(0.7 * i) for i in range(net.n)]
    st = net.evaluate(Vm, Va)
    worst = 0.0
    for l, (i, j, g, b, bc, k1, k2, shift, rate, amin, amax, has_ang) in enumerate(net.br):
        row = [r for r in net.branch if int(r[0]) in (net.bus_ids[i],) and int(r[1]) == net.bus_ids[j]]
        row = row[0]
        tap = row[8] or 1.0
        Y = complex(g, b) if (g or b) else 0j
        T = tap * complex(math.cos(shift), math.sin(shift))
        Yc = 0.5j * bc
        Vi = Vm[i] * complex(math.cos(Va[i]), math.sin(Va[i]))
        Vj = Vm[j] * complex(math.cos(Va[j]), math.sin(Va[j]))
        Sij = (Y + Yc).conjugate() * (abs(Vi) ** 2) / (abs(T) ** 2) - Y.conjugate() * Vi * Vj.conjugate() / T
        Sji = (Y + Yc).conjugate() * (abs(Vj) ** 2) - Y.conjugate() * Vi.conjugate() * Vj / T.conjugate()
        worst = max(worst, abs(Sij.real - st["Pij"][l]), abs(Sij.imag - st["Qij"][l]))
        worst = max(worst, abs(Sji.real - st["Pji"][l]), abs(Sji.imag - st["Qji"][l]))
    check(worst < 1e-12, "pi-model flows match the complex-arithmetic model (err %.2e)" % worst)

    # 2) analytic gradient vs finite differences, at a good point and a bad one
    obj = Objective(net, rho=1.0)
    x = initial_point(net, "data")
    for i in range(net.n):
        x[i] = min(max(x[i], net.VMIN[i]), net.VMAX[i])
    _gradient_check(obj, x, "near-feasible point", check)
    bad = list(x)
    for i in range(net.n):
        bad[i] = min(max(bad[i] * 0.93, 0.5), 1.4)
    for i in range(net.n, 2 * net.n):
        bad[i] += 0.05
    obj_bad = Objective(net, rho=1.0)
    obj_bad.mu = [1.0] * obj_bad.n_ineq  # active multipliers: the penalty branch
    _gradient_check(obj_bad, bad, "violating point", check)

    # 3) the per-bus economic dispatch: bounds, total, and cost vs a naive split
    bus = 1  # the synthetic case has two units plus a condenser on bus 2
    bus2 = net.gen_bus[3]
    shares_ok = True
    for total in [-5.0, 0.0, 0.5, 2.0, 6.0, 50.0]:
        vals, lam = net.split_pg(bus2, total)
        ks = net.gen_at_bus[bus2]
        lo = min(total, net.PB_LO[bus2])
        hi = max(total, net.PB_HI[bus2])
        shares_ok = shares_ok and (abs(sum(vals) - min(max(total, net.PB_LO[bus2]), net.PB_HI[bus2])) < 1e-9)
        for k, v in zip(ks, vals):
            shares_ok = shares_ok and (v <= net.PMAX[k] + 1e-12 and v >= net.PMIN[k] - 1e-12)
    check(shares_ok, "split_pg respects every unit box and reproduces the bus total")
    vals, lam = net.split_pg(bus2, 1.0)
    condenser = [k for k in net.gen_at_bus[bus2] if net.PMAX[k] <= 0.0]
    check(all(vals[net.gen_at_bus[bus2].index(k)] == 0.0 for k in condenser),
          "a PMAX = PMIN = 0 condenser is never given active power")
    interior = [(k, net.p_marginal(k, v)) for k, v in zip(net.gen_at_bus[bus2], vals)
                if net.PMIN[k] < v < net.PMAX[k] and net.c2[k] > 0.0]
    if len(interior) > 1:
        spread = max(m for _, m in interior) - min(m for _, m in interior)
        check(spread < 1e-6 * max(1.0, abs(lam)), "interior units share one marginal cost")
    vals, lam = net.split_pg(bus2, net.PB_HI[bus2] + 0.5)
    check(lam == 0.0 and all(abs(v - net.PMAX[k]) < 1e-12
                             for k, v in zip(net.gen_at_bus[bus2], vals)),
          "a saturated bus reports zero marginal cost (its value function is flat)")
    vals, lam = net.split_pg(bus2, net.PB_LO[bus2] - 0.5)
    check(lam == 0.0, "an under-generated bus reports zero marginal cost")

    # 4) the network-free dispatch really is the cheapest one at that total
    total = sum(net.PD) + 0.2
    pg = net.dispatch_total(total)
    check(abs(sum(pg) - total) < 1e-9, "dispatch_total reproduces the system total")
    check(all(net.PMIN[k] - 1e-12 <= pg[k] <= net.PMAX[k] + 1e-12 for k in range(net.ng)),
          "dispatch_total respects every unit box")
    greedy = [0.0] * net.ng
    remaining = total
    for k in sorted([k for k in range(net.ng) if net.gen_on[k]], key=lambda k: net.c1[k]):
        take = min(max(net.PMAX[k] - net.PMIN[k], 0.0), remaining)
        greedy[k] = net.PMIN[k] + take
        remaining -= take
    check(net.cost_of_pg(pg) <= net.cost_of_pg(greedy) + 1e-9,
          "merit-order dispatch is at least as cheap as filling by c1 (%.2f <= %.2f)"
          % (net.cost_of_pg(pg), net.cost_of_pg(greedy)))

    # 5) end-to-end solve is feasible, including the generator boxes
    res = solve_acopf(net, outer=4, inner=300, verbose=False,
                      time_limit=120, retries=False)
    rep = res["report"]
    fc = rep["feasibility_check"]
    check(fc["max_p_mismatch_MW"] < 1e-3, "P mismatch small (%.2e MW)" % fc["max_p_mismatch_MW"])
    check(fc["max_q_mismatch_MVAr"] < 1e-3, "Q mismatch small (%.2e MVAr)" % fc["max_q_mismatch_MVAr"])
    check(fc["max_voltage_violation_pu"] < 1e-6, "no voltage violation (%.2e pu)" % fc["max_voltage_violation_pu"])
    check(fc["max_branch_overload_MVA"] < 1e-3, "no branch overload (%.2e MVA)" % fc["max_branch_overload_MVA"])
    gb = gen_bound_violations(net, rep)
    check(gb["max_p_violation_MW"] < 1e-3, "generator P inside its box (%.2e MW)" % gb["max_p_violation_MW"])
    check(gb["max_q_violation_MVAr"] < 1e-2, "generator Q inside its box (%.2e MVAr)" % gb["max_q_violation_MVAr"])
    check(len(rep["buses"]) == net.n, "one entry per bus")
    check(len(rep["generators"]) == net.ng, "one entry per generator")
    check(rep["summary"]["total_losses_MW"] > 0.0, "losses positive (%.3f MW)" % rep["summary"]["total_losses_MW"])
    bound = economic_dispatch_lower_bound(net)
    check(
        rep["summary"]["total_cost_per_hour"] >= bound - 1e-6 * max(1.0, bound),
        "cost is not below the network-free lower bound (%.6e >= %.6e)"
        % (rep["summary"]["total_cost_per_hour"], bound),
    )
    check(not validate_report(rep, net),
          "report validates against the network (%s)" % (validate_report(rep, net)[:2] or "ok"))

    # 5b) tight-band stress test: a 16-bus synthetic case with VMAX - VMIN = 0.12,
    #     the common "every voltage bound is close to active" setting that was
    #     making the shipped solver report a dispatch a few percent below the
    #     true feasible optimum (the voltage-clamp polish is what closes it).
    tight = _synthetic_case(10, 11)
    for row in tight["bus"]:
        row[11], row[12] = 1.06, 0.94
    tight_net = Network(tight)
    tres = solve_acopf(tight_net, outer=3, inner=200, verbose=False,
                       time_limit=60, retries=False)
    trep = tres["report"]
    tfc = trep["feasibility_check"]
    tbound = economic_dispatch_lower_bound(tight_net)
    check(tfc["max_voltage_violation_pu"] < 1e-6,
          "tight-band (V in [0.94, 1.06]): voltage clamp holds (%.2e pu)"
          % tfc["max_voltage_violation_pu"])
    check(
        trep["summary"]["total_cost_per_hour"] >= tbound - 1e-6 * max(1.0, tbound),
        "tight-band: cost is not below the network-free lower bound (%.6e >= %.6e)"
        % (trep["summary"]["total_cost_per_hour"], tbound),
    )

    # 6) the self-contained report agrees with the shared report helper,
    #    checked on a perturbed point so the violation fields are non-zero
    if _report_utils is not None:
        Vm = [v * 1.04 for v in res["Vm"]]
        Va = [a + 0.03 for a in res["Va"]]
        st = net.evaluate(Vm, Va)
        _, _, Pg, Qg = net.dispatch(Vm, st)
        shared = _report_utils.build_report(
            net.bus, net.gen, net.branch, net.gencost, Vm, Va, Pg, Qg,
            baseMVA=net.baseMVA, solver_status="optimal",
        )
        local = net._report_local(Vm, Va, st, Pg, Qg, "optimal", 10)

        def same(x, y, path=""):
            if isinstance(x, dict):
                if set(x) != set(y):
                    return path
                for k in x:
                    bad = same(x[k], y[k], path + "/" + k)
                    if bad:
                        return bad
                return None
            if isinstance(x, list):
                if len(x) != len(y):
                    return path
                for i, (u, v) in enumerate(zip(x, y)):
                    bad = same(u, v, path + "[%d]" % i)
                    if bad:
                        return bad
                return None
            if isinstance(x, str) or isinstance(y, str):
                return None if x == y else path
            return None if abs(x - y) <= 1e-9 * max(1.0, abs(x)) else path

        bad = same(shared, local)
        check(bad is None, "solver report agrees with report_utils.py" + ("" if bad is None else " (%s)" % bad))
    else:
        check(True, "report_utils.py not on the path; using the built-in report")
    if verbose:
        print("  selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _initial_report(net: Network, init: str = "data") -> Dict[str, object]:
    """A valid report for the initial guess (used to write a file immediately)."""
    x = initial_point(net, init)
    Vm = x[:net.n]
    Va = x[net.n:]
    st = net.evaluate(Vm, Va)
    _, _, Pg, Qg = net.dispatch(Vm, st)
    rep = net.report(Vm, Va, solver_status="optimal", Pg=Pg, Qg=Qg)
    margin = feasibility_margins(dict(rep["feasibility_check"],
                                      **gen_bound_violations(net, rep)))
    rep["summary"]["solver_status"] = "optimal" if margin <= STATUS_MARGIN_TOL else "suboptimal"
    return rep


def _write_report_atomic(path: str, report: Dict[str, object]) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(report, fh, indent=2)
    os.replace(tmp, path)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Standard-library AC optimal power flow.")
    ap.add_argument("network", nargs="?", help="MATPOWER-format network JSON")
    ap.add_argument("--out", default=None, help="where to write report.json")
    ap.add_argument("--init", default="data", choices=["data", "flat", "mid"])
    ap.add_argument("--rho0", type=float, default=10.0)
    ap.add_argument("--rho-growth", type=float, default=2.0)
    ap.add_argument("--rho-max", type=float, default=1e4,
                    help="cap on the augmented-Lagrangian penalty weight")
    ap.add_argument("--outer", type=int, default=12,
                    help="minimum augmented-Lagrangian iterations per start")
    ap.add_argument("--inner", type=int, default=500,
                    help="L-BFGS iterations per AL iteration")
    ap.add_argument("--feas-first", type=int, default=2,
                    help="iterations to spend on feasibility before optimising cost")
    ap.add_argument("--time-limit", type=float, default=600.0,
                    help="wall-clock budget in seconds (0 = no limit)")
    ap.add_argument("--no-retries", action="store_true", help="single start, no refinement pass")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest(verbose=not args.quiet)
    if not args.network:
        ap.error("network file required (or use --selftest)")

    net = Network.load(args.network)
    print(
        "case: %d buses, %d generators, %d branches, baseMVA %g"
        % (net.n, net.ng, len(net.br), net.baseMVA),
        flush=True,
    )

    if args.out:
        # Write a complete, valid report *before* solving: it is then updated
        # in place every time a better point is found.  Even if the process is
        # interrupted or hits its time limit, report.json already exits with
        # the right schema and the best point reached so far.
        _write_report_atomic(args.out, _initial_report(net, args.init))
        print("wrote initial %s (will be updated as the solve improves)" % args.out,
              flush=True)

    def on_progress(report: Dict[str, object]) -> None:
        if not args.out:
            return
        _write_report_atomic(args.out, report)
        if not args.quiet:
            fc = report["feasibility_check"]
            print("  updated %s: status=%s cost=%.6e mismatch=%.3g/%.3g MW/MVAr "
                  "Vviol=%.3g pu overload=%.3g MVA"
                  % (args.out, report["summary"]["solver_status"],
                     report["summary"]["total_cost_per_hour"],
                     fc["max_p_mismatch_MW"], fc["max_q_mismatch_MVAr"],
                     fc["max_voltage_violation_pu"], fc["max_branch_overload_MVA"]),
                  flush=True)

    res = solve_acopf(
        net,
        rho0=args.rho0,
        rho_growth=args.rho_growth,
        rho_max=args.rho_max,
        outer=args.outer,
        inner=args.inner,
        init=args.init,
        feas_first=args.feas_first,
        retries=not args.no_retries,
        time_limit=args.time_limit,
        verbose=not args.quiet,
        on_progress=on_progress,
    )
    report = res["report"]
    diag = diagnose(net, report, verbose=not args.quiet)
    problems = validate_report(report, net)
    if problems:
        print("report validation:")
        for p in problems[:20]:
            print("  - " + p)
    elif not args.quiet:
        print("  report validation: ok")
    if args.out:
        _write_report_atomic(args.out, report)
        print("wrote %s" % args.out)
    if diag["feasible"] < 1.0:
        print("  NOT a feasible operating point yet: the best point reached is in"
              " %s; re-run with a larger --time-limit (and/or more --outer/--inner)"
              " if there is time." % (args.out or "the returned report"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
