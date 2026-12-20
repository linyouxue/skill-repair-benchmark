"""
Branch pi-model power flow helpers (MATPOWER compatible, stdlib only).

Standard library only -- no numpy. The target image for these tasks has no
network access and no numpy/scipy/casadi, so anything that has to run there
must import from ``math`` and nothing else. Rows are accepted as plain Python
lists, tuples, or numpy rows (all support ``row[col]``), so this module works in
both kinds of environment.

Computes per-unit branch flows (P_ij, Q_ij, P_ji, Q_ji) using the same equations
as the supplied ``math-model.md``::

    S_ij = (Y + Yc_ij)* |V_i|^2 / |T_ij|^2 - Y*  V_i V_j* / T_ij
    S_ji = (Y + Yc_ji)* |V_j|^2            - Y*  V_i* V_j / T_ij*

with ``Y = 1/(r + jx)``, ``Yc = j b_c/2`` at each end, ``T_ij = tap * exp(j shift)``.
"""

from __future__ import annotations

import math
from typing import Dict, List, Sequence, Tuple


def deg2rad(deg: float) -> float:
    return float(deg) * math.pi / 180.0


def build_bus_id_to_idx(buses: Sequence[Sequence[float]]) -> Dict[int, int]:
    """Return mapping BUS_I -> 0-indexed row index."""
    return {int(buses[i][0]): i for i in range(len(buses))}


def branch_params(br: Sequence[float]) -> Dict[str, float]:
    """Series/charging/tap/shift parameters of one branch row.

    ``TAP == 0`` means "no transformer" in MATPOWER, i.e. tap 1.0.
    """
    r = float(br[2])
    x = float(br[3])
    bc = float(br[4]) if len(br) > 4 else 0.0

    tap = float(br[8]) if len(br) > 8 else 0.0
    if abs(tap) < 1e-12:
        tap = 1.0
    shift = deg2rad(float(br[9])) if len(br) > 9 else 0.0

    if abs(r) < 1e-12 and abs(x) < 1e-12:
        g = 0.0
        b = 0.0
    else:
        denom = r * r + x * x
        g = r / denom
        b = -x / denom

    return {"g": g, "b": b, "bc": bc, "tap": tap, "shift": shift}


def compute_branch_flows_pu(
    Vm: Sequence[float],
    Va: Sequence[float],
    br: Sequence[float],
    bus_id_to_idx: Dict[int, int],
) -> Tuple[float, float, float, float]:
    """
    Compute branch flows in per-unit: (P_ij, Q_ij, P_ji, Q_ji).

    Inputs:
    - Vm: bus voltage magnitudes (pu), aligned to the ``buses`` ordering
    - Va: bus voltage angles (rad), aligned to the ``buses`` ordering
    - br: one MATPOWER branch row:
      [F_BUS, T_BUS, BR_R, BR_X, BR_B, RATE_A, RATE_B, RATE_C, TAP, SHIFT,
       BR_STATUS, ANGMIN, ANGMAX]
    - bus_id_to_idx: mapping from bus id to index in Vm/Va

    Signs follow "power leaving the bus in each direction": a positive P_ij
    means real power flows i -> j.
    """
    p = branch_params(br)
    g, b, bc, tap, shift = p["g"], p["b"], p["bc"], p["tap"], p["shift"]

    i = bus_id_to_idx[int(br[0])]
    j = bus_id_to_idx[int(br[1])]
    Vm_i, Vm_j = float(Vm[i]), float(Vm[j])
    Va_i, Va_j = float(Va[i]), float(Va[j])

    k = 1.0 / tap
    k2 = k * k
    bc2 = 0.5 * bc

    # i -> j
    d = Va_i - Va_j - shift
    c, s = math.cos(d), math.sin(d)
    P_ij = g * Vm_i * Vm_i * k2 - Vm_i * Vm_j * k * (g * c + b * s)
    Q_ij = -(b + bc2) * Vm_i * Vm_i * k2 - Vm_i * Vm_j * k * (g * s - b * c)

    # j -> i (angle difference d' = -d, so cos d' = c and sin d' = -s)
    P_ji = g * Vm_j * Vm_j - Vm_i * Vm_j * k * (g * c - b * s)
    Q_ji = -(b + bc2) * Vm_j * Vm_j + Vm_i * Vm_j * k * (g * s + b * c)

    return P_ij, Q_ij, P_ji, Q_ji


def branch_flows_all(
    Vm: Sequence[float],
    Va: Sequence[float],
    branches: Sequence[Sequence[float]],
    bus_id_to_idx: Dict[int, int],
) -> Dict[str, List[float]]:
    """Flows for every branch; out-of-service branches get 0.0 in every array.

    Returns ``P_ij``, ``Q_ij``, ``P_ji``, ``Q_ji`` (pu) plus ``P_out``, ``Q_out``
    (per-bus sums of the power *leaving* each bus, pu). Sums for an open branch
    are skipped, so an out-of-service branch cannot pollute the bus injection.
    """
    n_bus = len(Vm)
    P_out = [0.0] * n_bus
    Q_out = [0.0] * n_bus
    P_ij, Q_ij, P_ji, Q_ji = [], [], [], []

    for br in branches:
        status = int(br[10]) if len(br) > 10 else 1
        if status != 1:
            P_ij.append(0.0)
            Q_ij.append(0.0)
            P_ji.append(0.0)
            Q_ji.append(0.0)
            continue
        i = bus_id_to_idx[int(br[0])]
        j = bus_id_to_idx[int(br[1])]
        a, b_, c_, d_ = compute_branch_flows_pu(Vm, Va, br, bus_id_to_idx)
        P_ij.append(a)
        Q_ij.append(b_)
        P_ji.append(c_)
        Q_ji.append(d_)
        P_out[i] += a
        Q_out[i] += b_
        P_out[j] += c_
        Q_out[j] += d_

    return {
        "P_ij": P_ij,
        "Q_ij": Q_ij,
        "P_ji": P_ji,
        "Q_ji": Q_ji,
        "P_out": P_out,
        "Q_out": Q_out,
    }


def is_in_service(branch: Sequence[float]) -> bool:
    return (int(branch[10]) if len(branch) > 10 else 1) == 1


def angle_bounds_rad(br: Sequence[float]) -> Tuple[float, float]:
    """Return ``(rad_min, rad_max)`` for the forward orientation.

    MATPOWER's ``ANGMIN/ANGMAX`` are degrees and the ``+-360`` pair means "no
    limit"; ``+-0`` is *not* a no-limit marker, so it is left as a real bound.
    """
    amin = float(br[11]) if len(br) > 11 else -360.0
    amax = float(br[12]) if len(br) > 12 else 360.0
    return deg2rad(amin), deg2rad(amax)


def has_angle_limit(br: Sequence[float], tol_deg: float = 1e-6) -> bool:
    amin = float(br[11]) if len(br) > 11 else -360.0
    amax = float(br[12]) if len(br) > 12 else 360.0
    return (amax < 360.0 - tol_deg) or (amin > -360.0 + tol_deg)
