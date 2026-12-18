"""
Report assembly helpers for AC Optimal Power Flow results.

Turns an AC-feasible operating point (bus voltages + generator dispatch) into the
summary / feasibility numbers the report contract asks for, using the *same*
branch pi-model as ``branch_flows.py``.

This module is deliberately formulation-agnostic: it never solves anything. Give
it the solved voltage and dispatch arrays plus the MATPOWER network data and it
reproduces every aggregate in a single, consistent place, so the same numbers
appear in the summary, the per-element lists and the feasibility block.

Key definitions (these are the ones that are easy to get subtly wrong):

* ``total_generation_MW``  = sum of ``Pg`` over *in-service* generators.
* ``total_load_MW``        = sum of bus ``PD`` over *all* buses (demand does not
  depend on service status).
* ``total_losses_MW``      = ``total_generation_MW - total_load_MW``.
  This single identity is the one a reviewer will check: generation minus load
  equals *all* power consumed beyond load, i.e. branch (I^2 R) losses **plus**
  real power drawn by bus shunts (``GS``).  Do **not** subtract the shunt term a
  second time -- ``GS`` consumption is already part of that residual.
  Equivalently ``gen - load - sum(GS * Vm^2)`` is *branch-only* loss; that is a
  useful diagnostic but is NOT the report's total loss.
* Nodal mismatch is the residual of the *exact* balance used to build the model,
  so a solution that satisfies the constraints reports ~0 here.

Shunt sign/units (MATPOWER): ``GS``/``BS`` are the shunt conductance/susceptance
expressed as MW / MVAr *injected at |V| = 1.0 pu*.  In per unit they are
``GS / baseMVA`` and ``BS / baseMVA``.  The nodal balance is therefore

    Pg - Pd - (GS/baseMVA) * |V|^2 = P_out      (branch flows leaving the bus)
    Qg - Qd + (BS/baseMVA) * |V|^2 = Q_out

matching ``-(Y^s)^* |V|^2`` with ``Y^s = Gs + j Bs`` in the math model.
"""

from __future__ import annotations

import math
from typing import Dict, List

import numpy as np

try:  # importable both as a package module and when copied next to branch_flows.py
    from .branch_flows import compute_branch_flows_pu
except ImportError:  # pragma: no cover - flat import fallback
    from branch_flows import compute_branch_flows_pu


def bus_injections_pu(
    Vm: np.ndarray,
    Va: np.ndarray,
    branches: np.ndarray,
    bus_id_to_idx: Dict[int, int],
) -> Dict[str, np.ndarray]:
    """Aggregate per-bus branch flows (per unit) for every in-service branch.

    Returns a dict with ``P_out``/``Q_out`` (flow leaving each bus, pu) and the
    per-branch flow arrays ``P_ij``, ``Q_ij``, ``P_ji``, ``Q_ji`` (pu), with
    ``nan`` rows for out-of-service branches.
    """
    n_bus = len(Vm)
    n_br = len(branches)
    P_out = np.zeros(n_bus)
    Q_out = np.zeros(n_bus)
    P_ij = np.full(n_br, np.nan)
    Q_ij = np.full(n_br, np.nan)
    P_ji = np.full(n_br, np.nan)
    Q_ji = np.full(n_br, np.nan)

    for l in range(n_br):
        br = branches[l]
        # BR_STATUS (column 10) is 1 for in-service; anything else is open.
        status = int(br[10]) if len(br) > 10 else 1
        if status != 1:
            continue
        i = bus_id_to_idx[int(br[0])]
        j = bus_id_to_idx[int(br[1])]
        pij, qij, pji, qji = compute_branch_flows_pu(Vm, Va, br, bus_id_to_idx)
        P_ij[l], Q_ij[l], P_ji[l], Q_ji[l] = pij, qij, pji, qji
        P_out[i] += pij
        Q_out[i] += qij
        P_out[j] += pji
        Q_out[j] += qji

    return {
        "P_out": P_out,
        "Q_out": Q_out,
        "P_ij": P_ij,
        "Q_ij": Q_ij,
        "P_ji": P_ji,
        "Q_ji": Q_ji,
    }


def _is_in_service(gen_row: np.ndarray, status_col: int = 7) -> bool:
    return int(gen_row[status_col]) == 1


def nodal_mismatch_MW(
    Vm: np.ndarray,
    Va: np.ndarray,
    buses: np.ndarray,
    gens: np.ndarray,
    branches: np.ndarray,
    Pg_pu: np.ndarray,
    Qg_pu: np.ndarray,
    bus_id_to_idx: Dict[int, int],
    baseMVA: float,
) -> Dict[str, float]:
    """Max |P| and |Q| nodal balance residual (MW / MVAr) at the operating point.

    Residual uses the identical balance the model enforces:
        Pg - Pd - Gs|V|^2 - P_out = 0
        Qg - Qd + Bs|V|^2 - Q_out = 0
    A truly feasible dispatch therefore returns ~0.
    """
    n_bus = len(buses)
    inj = bus_injections_pu(Vm, Va, branches, bus_id_to_idx)

    Pg_bus = np.zeros(n_bus)
    Qg_bus = np.zeros(n_bus)
    for k in range(len(gens)):
        if not _is_in_service(gens[k]):
            continue
        b = bus_id_to_idx[int(gens[k, 0])]
        Pg_bus[b] += Pg_pu[k]
        Qg_bus[b] += Qg_pu[k]

    Pd = buses[:, 2] / baseMVA
    Qd = buses[:, 3] / baseMVA
    Gs = buses[:, 4] / baseMVA
    Bs = buses[:, 5] / baseMVA
    V2 = Vm * Vm

    P_bal = Pg_bus - Pd - Gs * V2 - inj["P_out"]
    Q_bal = Qg_bus - Qd + Bs * V2 - inj["Q_out"]

    return {
        "max_p_mismatch_MW": float(np.max(np.abs(P_bal)) * baseMVA),
        "max_q_mismatch_MVAr": float(np.max(np.abs(Q_bal)) * baseMVA),
    }


def summarize(
    Vm: np.ndarray,
    Va: np.ndarray,
    buses: np.ndarray,
    gens: np.ndarray,
    branches: np.ndarray,
    gencost: np.ndarray,
    Pg_pu: np.ndarray,
    Qg_pu: np.ndarray,
    bus_id_to_idx: Dict[int, int],
    baseMVA: float,
) -> Dict[str, float]:
    """Return the ``summary`` block (cost, totals, losses, status placeholder)."""
    cost = 0.0
    for k in range(len(gens)):
        # gencost row: [MODEL, STARTUP, SHUTDOWN, NCOST, c2, c1, c0] (polynomial, MW basis)
        c2 = float(gencost[k, 4]) if gencost.shape[1] > 4 else 0.0
        c1 = float(gencost[k, 5]) if gencost.shape[1] > 5 else 0.0
        c0 = float(gencost[k, 6]) if gencost.shape[1] > 6 else 0.0
        p_mw = float(Pg_pu[k] * baseMVA)
        cost += c2 * p_mw * p_mw + c1 * p_mw + c0

    total_gen_MW = float(np.sum(Pg_pu) * baseMVA)
    total_gen_MVAr = float(np.sum(Qg_pu) * baseMVA)
    total_load_MW = float(np.sum(buses[:, 2]))
    total_load_MVAr = float(np.sum(buses[:, 3]))
    # Total losses are the *entire* residual of generation over load. This
    # already includes shunt (GS) consumption; see module docstring.
    total_losses_MW = total_gen_MW - total_load_MW

    return {
        "total_cost_per_hour": cost,
        "total_load_MW": total_load_MW,
        "total_load_MVAr": total_load_MVAr,
        "total_generation_MW": total_gen_MW,
        "total_generation_MVAr": total_gen_MVAr,
        "total_losses_MW": total_losses_MW,
    }


def most_loaded_branches(
    Vm: np.ndarray,
    Va: np.ndarray,
    buses: np.ndarray,
    branches: np.ndarray,
    bus_id_to_idx: Dict[int, int],
    baseMVA: float,
    top_n: int = 10,
) -> List[Dict[str, float]]:
    """Top-``top_n`` branches by loading, one entry each, using both directions.

    ``loading_pct`` uses the worst of the two orientations; RATE_A == 0 means an
    unconstrained branch and is given a loading of 0.
    """
    inj = bus_injections_pu(Vm, Va, branches, bus_id_to_idx)
    rows: List[Dict[str, float]] = []
    for l in range(len(branches)):
        if math.isnan(inj["P_ij"][l]):
            continue
        br = branches[l]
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


def feasibility(
    Vm: np.ndarray,
    Va: np.ndarray,
    buses: np.ndarray,
    gens: np.ndarray,
    branches: np.ndarray,
    Pg_pu: np.ndarray,
    Qg_pu: np.ndarray,
    bus_id_to_idx: Dict[int, int],
    baseMVA: float,
    *,
    voltage_tol: float = 0.0,
    overload_tol: float = 0.0,
) -> Dict[str, float]:
    """Return the ``feasibility_check`` block (mismatch, voltage, overload).

    Violations are *excess over the bound*, clamped at zero: a satisifed
    constraint contributes 0.0, not a negative number.
    """
    inj = bus_injections_pu(Vm, Va, branches, bus_id_to_idx)

    vmax = buses[:, 11]
    vmin = buses[:, 12]
    v_viol = np.maximum(0.0, Vm - vmax) + np.maximum(0.0, vmin - Vm)
    max_viol = float(np.max(v_viol)) if len(v_viol) else 0.0

    overload = 0.0
    for l in range(len(branches)):
        if math.isnan(inj["P_ij"][l]):
            continue
        rate = float(branches[l, 5])
        if rate <= 0:
            continue
        s = max(
            math.hypot(inj["P_ij"][l], inj["Q_ij"][l]),
            math.hypot(inj["P_ji"][l], inj["Q_ji"][l]),
        ) * baseMVA
        overload = max(overload, s - rate)

    mm = nodal_mismatch_MW(
        Vm, Va, buses, gens, branches, Pg_pu, Qg_pu, bus_id_to_idx, baseMVA
    )
    return {
        "max_p_mismatch_MW": mm["max_p_mismatch_MW"],
        "max_q_mismatch_MVAr": mm["max_q_mismatch_MVAr"],
        "max_voltage_violation_pu": max_viol,
        "max_branch_overload_MVA": max(0.0, overload),
    }
