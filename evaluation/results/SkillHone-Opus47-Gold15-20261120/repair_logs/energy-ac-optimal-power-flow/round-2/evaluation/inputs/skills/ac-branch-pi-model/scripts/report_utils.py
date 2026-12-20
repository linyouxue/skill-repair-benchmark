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


def generator_dispatch_pu(
    buses: Sequence[Sequence[float]],
    gens: Sequence[Sequence[float]],
    P_out: Sequence[float],
    Q_out: Sequence[float],
    Vm: Sequence[float],
    bus_id_to_idx: Dict[int, int],
    baseMVA: float,
) -> tuple:
    """Recover ``Pg, Qg`` (pu) per generator row from the bus balance.

    ``Pg_bus = P_out + PD + GS|V|^2`` (pu) and ``Qg_bus = Q_out + QD - BS|V|^2``.
    When a bus hosts several in-service generators the bus total is shared in
    proportion to ``PMAX-PMIN`` (``QMAX-QMIN``); with the usual one-generator-per-
    bus data this is exact. Out-of-service generators get 0.
    """
    n_gen = len(gens)
    p_share = [0.0] * n_gen
    q_share = [0.0] * n_gen
    by_bus: Dict[int, List[int]] = {}
    for k, g in enumerate(gens):
        if not gen_in_service(g):
            continue
        by_bus.setdefault(bus_id_to_idx[int(g[0])], []).append(k)

    for b, gidx in by_bus.items():
        w = [max(float(gens[k][8]) - float(gens[k][9]), 0.0) or 1.0 for k in gidx]
        sw = sum(w)
        for k, wk in zip(gidx, w):
            p_share[k] = wk / sw
        wq = [max(float(gens[k][3]) - float(gens[k][4]), 0.0) or 1.0 for k in gidx]
        swq = sum(wq)
        for k, wk in zip(gidx, wq):
            q_share[k] = wk / swq

    Pg = [0.0] * n_gen
    Qg = [0.0] * n_gen
    for k, g in enumerate(gens):
        if not gen_in_service(g):
            continue
        b = bus_id_to_idx[int(g[0])]
        v2 = Vm[b] * Vm[b]
        p_bus = P_out[b] + buses[b][2] / baseMVA + buses[b][4] / baseMVA * v2
        q_bus = Q_out[b] + buses[b][3] / baseMVA - buses[b][5] / baseMVA * v2
        Pg[k] = p_bus * p_share[k]
        Qg[k] = q_bus * q_share[k]
    return Pg, Qg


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
            buses, gens, inj["P_out"], inj["Q_out"], Vm, bus_id_to_idx, baseMVA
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
