"""
Report assembly helpers for AC Optimal Power Flow results (stdlib only).

Standard library only -- no numpy. Accepts plain lists, tuples or numpy rows /
arrays (everything is accessed as ``row[col]``), so it runs on images without
numpy, which is the normal case for these tasks.

Turns a *solved* operating point (bus voltages + generator dispatch) into the
report blocks a task asks for, using the same branch pi-model as
``branch_flows.py``. It never solves anything and never invents values: every
number is derived from the point you pass in, so the summary, the per-element
lists and the feasibility block can never disagree with each other.

Column layout assumed (MATPOWER):

* ``bus``    : 0 BUS_I, 1 TYPE, 2 PD, 3 QD, 4 GS, 5 BS, 6 AREA, 7 VM, 8 VA,
               9 BASE_KV, 10 ZONE, 11 VMAX, 12 VMIN
* ``gen``    : 0 GEN_BUS, 1 PG, 2 QG, 3 QMAX, 4 QMIN, 5 VG, 6 MBASE,
               7 GEN_STATUS, 8 PMAX, 9 PMIN
* ``branch`` : 0 F_BUS, 1 T_BUS, 2 R, 3 X, 4 B, 5 RATE_A, 6 RATE_B, 7 RATE_C,
               8 TAP, 9 SHIFT, 10 BR_STATUS, 11 ANGMIN, 12 ANGMAX
* ``gencost``: 0 MODEL, 1 STARTUP, 2 SHUTDOWN, 3 NCOST, 4 c2, 5 c1, 6 c0
               (polynomial, coefficients in **MW**)

Units: ``PD/QD`` MW/MVAr, ``GS/BS`` MW/MVAr at |V| = 1 pu, ``PG/QG`` MW/MVAr,
``RATE_A`` MVA, angles in the data are degrees, voltages pu.

Key definitions that are easy to get subtly wrong:

* ``total_generation_MW`` = sum of reported ``pg_MW`` over all generator rows
  (out-of-service generators report 0).
* ``total_load_MW``       = sum of bus ``PD`` over *all* buses.
* ``total_losses_MW``     = ``total_generation_MW - total_load_MW``: the whole
  residual of generation over load, which already includes real power drawn by
  shunts (``GS``). Do **not** subtract the shunt term a second time.
* ``total_cost_per_hour`` = sum over **all** generator rows of the polynomial
  evaluated at that row's reported ``pg_MW`` (in MW), matching a checker that
  re-evaluates ``gencost`` from the report itself.
* Nodal mismatch = the exact balance the model enforces, so a genuinely
  AC-feasible point reports ``~0``; report the real numbers, never a constant.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence

try:  # importable as a package module or when copied next to branch_flows.py
    from .branch_flows import (
        branch_flows_all,
        build_bus_id_to_idx,
        has_angle_limit,
        is_in_service,
    )
except ImportError:  # pragma: no cover - flat import fallback
    from branch_flows import (  # type: ignore
        branch_flows_all,
        build_bus_id_to_idx,
        has_angle_limit,
        is_in_service,
    )


def gen_in_service(gen: Sequence[float], status_col: int = 7) -> bool:
    return (int(gen[status_col]) if len(gen) > status_col else 1) == 1


def bus_injections_pu(
    Vm: Sequence[float],
    Va: Sequence[float],
    branches: Sequence[Sequence[float]],
    bus_id_to_idx: Dict[int, int],
) -> Dict[str, List[float]]:
    """Per-bus branch-flow sums (pu) plus the individual branch flows."""
    return branch_flows_all(Vm, Va, branches, bus_id_to_idx)


def _marginal_mw(gencost: Sequence[Sequence[float]], k: int, p_mw: float) -> float:
    """d(cost)/dP for unit ``k`` at ``p_mw``, in currency per MWh."""
    row = gencost[k] if k < len(gencost) else []
    c2 = float(row[4]) if len(row) > 4 else 0.0
    c1 = float(row[5]) if len(row) > 5 else 0.0
    return 2.0 * c2 * p_mw + c1


def _split_bus_p(
    ks: Sequence[int],
    gens: Sequence[Sequence[float]],
    gencost: Sequence[Sequence[float]],
    total_mw: float,
) -> List[float]:
    """Cheapest split of one bus's P total (MW) over the units on that bus.

    Equalising the marginal cost inside the PMIN/PMAX boxes.  A proportional
    share is *not* a safe substitute: it puts a synchronous condenser
    (``PMAX == PMIN == 0``) at a positive output and leaves the reported
    dispatch outside its own box, which makes the reported cost an
    unattainable one.  When the bus total is outside the aggregate range the
    split saturates at the bound (the caller reports the violation).
    """
    lo = [float(gens[k][9]) for k in ks]
    hi = [float(gens[k][8]) for k in ks]
    lo_sum = sum(lo)
    hi_sum = sum(hi)
    if total_mw <= lo_sum:
        return lo
    if total_mw >= hi_sum:
        return hi
    if len(ks) == 1:
        return [min(max(total_mw, lo[0]), hi[0])]

    def alloc(lam: float) -> List[float]:
        out = []
        for j, k in enumerate(ks):
            row = gencost[k] if k < len(gencost) else []
            c2 = float(row[4]) if len(row) > 4 else 0.0
            c1 = float(row[5]) if len(row) > 5 else 0.0
            if c2 > 0.0:
                p = (lam - c1) / (2.0 * c2)
            else:  # linear cost: a step at its own price
                p = lo[j] if lam < c1 else hi[j]
            out.append(lo[j] if p < lo[j] else (hi[j] if p > hi[j] else p))
        return out

    # the bracket must sit strictly outside the cheapest/dearest marginal cost,
    # otherwise a linear-cost unit's step lands on the bracket end and the
    # bisection saturates every unit
    a = min(_marginal_mw(gencost, k, lo[j]) for j, k in enumerate(ks))
    c = max(_marginal_mw(gencost, k, hi[j]) for j, k in enumerate(ks))
    pad = max(1e-6, 1e-1 * (c - a))
    a -= pad
    c += pad
    for _ in range(80):
        m = 0.5 * (a + c)
        if sum(alloc(m)) < total_mw:
            a = m
        else:
            c = m
        if c - a <= 1e-13 * max(1.0, abs(c)):
            break
    p_mw = alloc(0.5 * (a + c))
    res = total_mw - sum(p_mw)
    if abs(res) > 1e-9:  # finish the job when a linear unit sat on its price
        order = sorted(range(len(ks)), key=lambda j: _marginal_mw(gencost, ks[j], p_mw[j]))
        if res < 0:
            order.reverse()
        for j in order:
            room = (hi[j] - p_mw[j]) if res > 0 else (p_mw[j] - lo[j])
            if room <= 0.0:
                continue
            step = room if room < abs(res) else abs(res)
            p_mw[j] += step if res > 0 else -step
            res -= step if res > 0 else -step
            if abs(res) <= 1e-9:
                break
    return p_mw


def _split_bus_q(ks: Sequence[int], gens: Sequence[Sequence[float]], total_mvar: float) -> List[float]:
    """Split a bus's Q total, interpolating between the aggregate QMIN and QMAX.

    Reactive output carries no cost, so any feasible split is equivalent; the
    linear interpolation keeps every unit inside its own box.
    """
    lo = [float(gens[k][4]) for k in ks]
    hi = [float(gens[k][3]) for k in ks]
    if len(ks) == 1:
        return [min(max(total_mvar, lo[0]), hi[0])]
    span = sum(hi) - sum(lo)
    t = 0.0 if span <= 0.0 else (total_mvar - sum(lo)) / span
    t = 1.0 if t > 1.0 else (0.0 if t < 0.0 else t)
    out = [lo[j] + t * (hi[j] - lo[j]) for j in range(len(ks))]
    res = total_mvar - sum(out)
    if abs(res) > 1e-12:
        for j in range(len(ks)):
            room = (hi[j] - out[j]) if res > 0 else (out[j] - lo[j])
            if room <= 0.0:
                continue
            step = room if room < abs(res) else abs(res)
            out[j] += step if res > 0 else -step
            res -= step if res > 0 else -step
            if abs(res) <= 1e-12:
                break
    return out


def generator_dispatch_pu(
    buses: Sequence[Sequence[float]],
    gens: Sequence[Sequence[float]],
    P_out: Sequence[float],
    Q_out: Sequence[float],
    Vm: Sequence[float],
    bus_id_to_idx: Dict[int, int],
    baseMVA: float,
    gencost: Optional[Sequence[Sequence[float]]] = None,
) -> tuple:
    """Recover ``Pg, Qg`` (pu) per generator row from the bus balance.

    ``Pg_bus = P_out + PD + GS|V|^2`` (pu) and ``Qg_bus = Q_out + QD - BS|V|^2``.
    When a bus hosts several in-service generators the bus total is split with
    the small economic dispatch of :func:`_split_bus_p` (cheapest first, inside
    every unit's PMIN/PMAX) and :func:`_split_bus_q`; with the usual
    one-generator-per-bus data that is just the bus total.  Out-of-service
    generators get 0.
    """
    n_gen = len(gens)
    by_bus: Dict[int, List[int]] = {}
    for k, g in enumerate(gens):
        if not gen_in_service(g):
            continue
        by_bus.setdefault(bus_id_to_idx[int(g[0])], []).append(k)

    Pg = [0.0] * n_gen
    Qg = [0.0] * n_gen
    for b, ks in by_bus.items():
        v2 = Vm[b] * Vm[b]
        p_bus = (P_out[b] + buses[b][2] / baseMVA + buses[b][4] / baseMVA * v2) * baseMVA
        q_bus = (Q_out[b] + buses[b][3] / baseMVA - buses[b][5] / baseMVA * v2) * baseMVA
        p_split = _split_bus_p(ks, gens, gencost or [], p_bus)
        q_split = _split_bus_q(ks, gens, q_bus)
        for k, p in zip(ks, p_split):
            Pg[k] = p / baseMVA
        for k, q in zip(ks, q_split):
            Qg[k] = q / baseMVA
    return Pg, Qg


def generator_bound_violations(
    gens: Sequence[Sequence[float]],
    Pg_pu: Sequence[float],
    Qg_pu: Sequence[float],
    baseMVA: float = 100.0,
) -> Dict[str, float]:
    """Worst P/Q bound violation (MW / MVAr) of a dispatch, clamped at zero.

    ``build_report``'s ``feasibility_check`` block covers the nodal balance, the
    voltage band and the branch ratings -- it does **not** cover the generator
    boxes, which are the group easiest to break by accident (and the one that
    silently buys a cheaper looking cost).  Check it explicitly:

    .. code-block:: python

        gb = generator_bound_violations(gens, Pg_pu, Qg_pu, baseMVA)
        assert gb["max_p_violation_MW"] < 1e-4 and gb["max_q_violation_MVAr"] < 1e-2
    """
    worst_p = 0.0
    worst_q = 0.0
    for k, g in enumerate(gens):
        if not gen_in_service(g):
            continue
        p = float(Pg_pu[k]) * baseMVA
        q = float(Qg_pu[k]) * baseMVA
        worst_p = max(worst_p, p - float(g[8]), float(g[9]) - p)
        worst_q = max(worst_q, q - float(g[3]), float(g[4]) - q)
    return {
        "max_p_violation_MW": max(0.0, worst_p),
        "max_q_violation_MVAr": max(0.0, worst_q),
    }


def cost_of_dispatch(gencost: Sequence[Sequence[float]], Pg_pu: Sequence[float], baseMVA: float) -> float:
    """Evaluate every generator's polynomial in the MW basis and sum it."""
    total = 0.0
    for k in range(len(Pg_pu)):
        row = gencost[k] if k < len(gencost) else []
        c2 = float(row[4]) if len(row) > 4 else 0.0
        c1 = float(row[5]) if len(row) > 5 else 0.0
        c0 = float(row[6]) if len(row) > 6 else 0.0
        p_mw = float(Pg_pu[k]) * baseMVA
        total += c2 * p_mw * p_mw + c1 * p_mw + c0
    return total


def nodal_mismatch_pu(
    Vm: Sequence[float],
    Va: Sequence[float],
    buses: Sequence[Sequence[float]],
    gens: Sequence[Sequence[float]],
    branches: Sequence[Sequence[float]],
    Pg_pu: Sequence[float],
    Qg_pu: Sequence[float],
    bus_id_to_idx: Dict[int, int],
    baseMVA: float,
) -> Dict[str, float]:
    """Max |P| / |Q| nodal balance residual (pu) at the operating point."""
    n_bus = len(buses)
    inj = bus_injections_pu(Vm, Va, branches, bus_id_to_idx)

    Pg_bus = [0.0] * n_bus
    Qg_bus = [0.0] * n_bus
    for k, g in enumerate(gens):
        if not gen_in_service(g):
            continue
        b = bus_id_to_idx[int(g[0])]
        Pg_bus[b] += Pg_pu[k]
        Qg_bus[b] += Qg_pu[k]

    worst_p = 0.0
    worst_q = 0.0
    for i in range(n_bus):
        v2 = Vm[i] * Vm[i]
        p = Pg_bus[i] - buses[i][2] / baseMVA - buses[i][4] / baseMVA * v2 - inj["P_out"][i]
        q = Qg_bus[i] - buses[i][3] / baseMVA + buses[i][5] / baseMVA * v2 - inj["Q_out"][i]
        worst_p = max(worst_p, abs(p))
        worst_q = max(worst_q, abs(q))
    return {"max_p_mismatch_pu": worst_p, "max_q_mismatch_pu": worst_q}


def branch_rows(
    Vm: Sequence[float],
    Va: Sequence[float],
    buses: Sequence[Sequence[float]],
    branches: Sequence[Sequence[float]],
    P_out: Sequence[float],
    Q_out: Sequence[float],
    baseMVA: float,
    top_n: int = 10,
) -> List[Dict[str, float]]:
    """``most_loaded_branches``: top N by the worst of the two orientations."""
    bus_id_to_idx = build_bus_id_to_idx(buses)
    inj = branch_flows_all(Vm, Va, branches, bus_id_to_idx)
    rows: List[Dict[str, float]] = []
    for l, br in enumerate(branches):
        if not is_in_service(br):
            continue
        rate = float(br[5])
        s_from = math.hypot(inj["P_ij"][l], inj["Q_ij"][l]) * baseMVA
        s_to = math.hypot(inj["P_ji"][l], inj["Q_ji"][l]) * baseMVA
        loading = 100.0 * max(s_from, s_to) / rate if rate > 0 else 0.0
        rows.append(
            {
                "from_bus": int(br[0]),
                "to_bus": int(br[1]),
                "loading_pct": loading,
                "flow_from_MVA": s_from,
                "flow_to_MVA": s_to,
                "limit_MVA": rate,
            }
        )
    rows.sort(key=lambda r: r["loading_pct"], reverse=True)
    return rows[:top_n]


def most_loaded_branches(
    Vm: Sequence[float],
    Va: Sequence[float],
    buses: Sequence[Sequence[float]],
    branches: Sequence[Sequence[float]],
    bus_id_to_idx: Optional[Dict[int, int]] = None,
    baseMVA: float = 100.0,
    top_n: int = 10,
) -> List[Dict[str, float]]:
    """Backwards-compatible name for :func:`branch_rows`."""
    return branch_rows(
        Vm, Va, buses, branches, [], [], baseMVA, top_n
    )


def summarize(
    Vm: Sequence[float],
    Va: Sequence[float],
    buses: Sequence[Sequence[float]],
    gens: Sequence[Sequence[float]],
    branches: Sequence[Sequence[float]],
    gencost: Sequence[Sequence[float]],
    Pg_pu: Sequence[float],
    Qg_pu: Sequence[float],
    bus_id_to_idx: Optional[Dict[int, int]] = None,
    baseMVA: float = 100.0,
) -> Dict[str, float]:
    """The ``summary`` block alone, for code that already has the other blocks."""
    total_gen_MW = sum(float(p) for p in Pg_pu) * baseMVA
    total_gen_MVAr = sum(float(q) for q in Qg_pu) * baseMVA
    total_load_MW = sum(float(b[2]) for b in buses)
    total_load_MVAr = sum(float(b[3]) for b in buses)
    return {
        "total_cost_per_hour": cost_of_dispatch(gencost, Pg_pu, baseMVA),
        "total_load_MW": total_load_MW,
        "total_load_MVAr": total_load_MVAr,
        "total_generation_MW": total_gen_MW,
        "total_generation_MVAr": total_gen_MVAr,
        "total_losses_MW": total_gen_MW - total_load_MW,
    }


def violations(
    Vm: Sequence[float],
    Va: Sequence[float],
    buses: Sequence[Sequence[float]],
    gens: Sequence[Sequence[float]],
    branches: Sequence[Sequence[float]],
    Pg_pu: Sequence[float],
    Qg_pu: Sequence[float],
    bus_id_to_idx: Dict[int, int],
    baseMVA: float,
) -> Dict[str, float]:
    """Excess-over-bound violations, clamped at zero (never negative).

    Every reported value is ``0.0`` exactly when the corresponding constraint is
    satisfied, so a feasible point reports all zeros.
    """
    inj = branch_flows_all(Vm, Va, branches, bus_id_to_idx)

    max_viol = 0.0
    for i, bus in enumerate(buses):
        vmax = float(bus[11]) if len(bus) > 11 else 1e9
        vmin = float(bus[12]) if len(bus) > 12 else -1e9
        max_viol = max(max_viol, Vm[i] - vmax, vmin - Vm[i])

    max_over = 0.0
    for l, br in enumerate(branches):
        if not is_in_service(br):
            continue
        rate = float(br[5])
        if rate <= 0:
            continue
        s = max(
            math.hypot(inj["P_ij"][l], inj["Q_ij"][l]),
            math.hypot(inj["P_ji"][l], inj["Q_ji"][l]),
        ) * baseMVA
        max_over = max(max_over, s - rate)

    mm = nodal_mismatch_pu(Vm, Va, buses, gens, branches, Pg_pu, Qg_pu, bus_id_to_idx, baseMVA)
    return {
        "max_p_mismatch_MW": mm["max_p_mismatch_pu"] * baseMVA,
        "max_q_mismatch_MVAr": mm["max_q_mismatch_pu"] * baseMVA,
        "max_voltage_violation_pu": max(0.0, max_viol),
        "max_branch_overload_MVA": max(0.0, max_over),
    }


def feasibility_check(**kwargs) -> Dict[str, float]:
    """Alias kept for readability at call sites."""
    return violations(**kwargs)


def build_report(
    buses: Sequence[Sequence[float]],
    gens: Sequence[Sequence[float]],
    branches: Sequence[Sequence[float]],
    gencost: Sequence[Sequence[float]],
    Vm: Sequence[float],
    Va: Sequence[float],
    Pg_pu: Optional[Sequence[float]] = None,
    Qg_pu: Optional[Sequence[float]] = None,
    baseMVA: float = 100.0,
    solver_status: str = "optimal",
    top_n: int = 10,
) -> Dict[str, object]:
    """Assemble the complete report dict from a solved operating point.

    ``Va`` is in radians (the data/solver convention); the report's ``va_deg``
    is degrees. ``Pg_pu``/``Qg_pu`` default to the dispatch implied by the
    voltages, so passing only voltages is enough for a power-flow solution.
    """
    bus_id_to_idx = build_bus_id_to_idx(buses)
    inj = branch_flows_all(Vm, Va, branches, bus_id_to_idx)
    if Pg_pu is None or Qg_pu is None:
        Pg_pu, Qg_pu = generator_dispatch_pu(
            buses, gens, inj["P_out"], inj["Q_out"], Vm, bus_id_to_idx, baseMVA, gencost=gencost
        )

    cost = cost_of_dispatch(gencost, Pg_pu, baseMVA)
    total_gen_MW = sum(float(p) for p in Pg_pu) * baseMVA
    total_gen_MVAr = sum(float(q) for q in Qg_pu) * baseMVA
    total_load_MW = sum(float(b[2]) for b in buses)
    total_load_MVAr = sum(float(b[3]) for b in buses)

    summary = {
        "total_cost_per_hour": cost,
        "total_load_MW": total_load_MW,
        "total_load_MVAr": total_load_MVAr,
        "total_generation_MW": total_gen_MW,
        "total_generation_MVAr": total_gen_MVAr,
        "total_losses_MW": total_gen_MW - total_load_MW,
        "solver_status": solver_status,
    }

    gen_rows = []
    for k, g in enumerate(gens):
        gen_rows.append(
            {
                "id": k + 1,
                "bus": int(g[0]),
                "pg_MW": float(Pg_pu[k]) * baseMVA,
                "qg_MVAr": float(Qg_pu[k]) * baseMVA,
                "pmin_MW": float(g[9]),
                "pmax_MW": float(g[8]),
                "qmin_MVAr": float(g[4]),
                "qmax_MVAr": float(g[3]),
            }
        )

    bus_rows = []
    for i, b in enumerate(buses):
        bus_rows.append(
            {
                "id": int(b[0]),
                "vm_pu": float(Vm[i]),
                "va_deg": math.degrees(float(Va[i])),
                "vmin_pu": float(b[12]) if len(b) > 12 else 0.0,
                "vmax_pu": float(b[11]) if len(b) > 11 else 0.0,
            }
        )

    return {
        "summary": summary,
        "generators": gen_rows,
        "buses": bus_rows,
        "most_loaded_branches": branch_rows(
            Vm, Va, buses, branches, inj["P_out"], inj["Q_out"], baseMVA, top_n
        ),
        "feasibility_check": violations(
            Vm, Va, buses, gens, branches, Pg_pu, Qg_pu, bus_id_to_idx, baseMVA
        ),
    }


def angle_limit_violation_deg(
    Va: Sequence[float],
    branches: Sequence[Sequence[float]],
    bus_id_to_idx: Dict[int, int],
) -> float:
    """Worst excess (degrees) over the forward ``ANGMIN/ANGMAX`` pair."""
    worst = 0.0
    for br in branches:
        if not is_in_service(br):
            continue
        if not has_angle_limit(br):
            continue
        i = bus_id_to_idx[int(br[0])]
        j = bus_id_to_idx[int(br[1])]
        d = Va[i] - Va[j]
        amin = math.radians(float(br[11])) if len(br) > 11 else -math.pi
        amax = math.radians(float(br[12])) if len(br) > 12 else math.pi
        worst = max(worst, d - amax, amin - d)
    return math.degrees(worst)
