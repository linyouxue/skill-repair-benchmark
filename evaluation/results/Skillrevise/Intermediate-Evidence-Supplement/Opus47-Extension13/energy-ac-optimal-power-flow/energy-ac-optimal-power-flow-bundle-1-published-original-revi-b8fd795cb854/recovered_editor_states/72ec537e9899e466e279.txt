"""ACOPF solver for the base case described in math-model.md.

Decision variables:
    Vm[i], Va[i] for each bus
    Pg[k], Qg[k] for each generator (per-unit)

Objective: sum of c2*(Pg_MW)^2 + c1*Pg_MW + c0 over generators.

Constraints:
    - Slack bus angle = 0
    - Generator P, Q bounds
    - Voltage magnitude bounds
    - Nodal power balance (real and reactive)
    - Branch MVA limits (both directions) using pi-model
    - Branch angle difference bounds
"""

import json
import math
import numpy as np
import casadi as ca


def main():
    with open("/root/network.json") as f:
        data = json.load(f)

    baseMVA = float(data["baseMVA"])
    bus = np.array(data["bus"], dtype=float)
    gen = np.array(data["gen"], dtype=float)
    branch = np.array(data["branch"], dtype=float)
    gencost = np.array(data["gencost"], dtype=float)

    n_bus = len(bus)
    n_gen = len(gen)
    n_br = len(branch)

    # bus column indices
    B_I, B_TYPE, B_PD, B_QD, B_GS, B_BS, B_AREA, B_VM, B_VA, B_KV, B_ZONE, B_VMAX, B_VMIN = range(13)
    # gen column indices
    G_BUS, G_PG, G_QG, G_QMAX, G_QMIN, G_VG, G_MBASE, G_STATUS, G_PMAX, G_PMIN = range(10)
    # branch column indices
    BR_F, BR_T, BR_R, BR_X, BR_B, BR_RA, BR_RB, BR_RC, BR_TAP, BR_SH, BR_ST, BR_AMIN, BR_AMAX = range(13)

    bus_id_to_idx = {int(bus[i, B_I]): i for i in range(n_bus)}
    ref_buses = [i for i in range(n_bus) if int(bus[i, B_TYPE]) == 3]
    assert len(ref_buses) >= 1, "No slack bus found"

    # Symbolic variables
    Vm = ca.MX.sym("Vm", n_bus)
    Va = ca.MX.sym("Va", n_bus)
    Pg = ca.MX.sym("Pg", n_gen)  # per-unit
    Qg = ca.MX.sym("Qg", n_gen)  # per-unit
    x = ca.vertcat(Vm, Va, Pg, Qg)

    # --- Objective ---
    # cost is polynomial in MW: c2*P^2 + c1*P + c0  (P in MW)
    obj = ca.MX(0)
    for k in range(n_gen):
        ncost = int(gencost[k, 3])
        # Coefficients are "highest order first"; NCOST=3 -> [c2, c1, c0]
        coeffs = gencost[k, 4:4 + ncost]
        P_MW = Pg[k] * baseMVA
        cost_k = ca.MX(0)
        # highest order first
        for order_idx, c in enumerate(coeffs):
            power = ncost - 1 - order_idx
            cost_k = cost_k + c * (P_MW ** power)
        obj = obj + cost_k

    # --- Build per-bus injection accumulators (symbolic) ---
    P_inj = [ca.MX(0) for _ in range(n_bus)]  # sum of generation - demand - shunt
    Q_inj = [ca.MX(0) for _ in range(n_bus)]

    # Add generation
    gen_bus_idx = np.array([bus_id_to_idx[int(gen[k, G_BUS])] for k in range(n_gen)])
    for k in range(n_gen):
        i = gen_bus_idx[k]
        P_inj[i] = P_inj[i] + Pg[k]
        Q_inj[i] = Q_inj[i] + Qg[k]

    # Subtract load (bus PD/QD in MW/MVAr -> pu)
    for i in range(n_bus):
        Pd_pu = bus[i, B_PD] / baseMVA
        Qd_pu = bus[i, B_QD] / baseMVA
        P_inj[i] = P_inj[i] - Pd_pu
        Q_inj[i] = Q_inj[i] - Qd_pu

    # Subtract shunt: -(Ys)* |V|^2  with Ys = (Gs + jBs)/baseMVA
    # P_shunt = Gs/baseMVA * |V|^2, Q_shunt_consumed = -Bs/baseMVA * |V|^2
    for i in range(n_bus):
        Gs_pu = bus[i, B_GS] / baseMVA
        Bs_pu = bus[i, B_BS] / baseMVA
        P_inj[i] = P_inj[i] - Gs_pu * Vm[i] ** 2
        Q_inj[i] = Q_inj[i] + Bs_pu * Vm[i] ** 2  # +Bs|V|^2 is reactive INJECTION

    # --- Branch flows (pi-model with transformer) ---
    # Track flow magnitude expressions for later limits
    # Also accumulate branch flows into P_inj/Q_inj = sum of flows leaving bus
    g_expr = []
    lbg = []
    ubg = []

    for b in range(n_br):
        if int(branch[b, BR_ST]) == 0:
            continue
        i = bus_id_to_idx[int(branch[b, BR_F])]
        j = bus_id_to_idx[int(branch[b, BR_T])]
        r = branch[b, BR_R]
        xr = branch[b, BR_X]
        bc = branch[b, BR_B]
        rate_a = branch[b, BR_RA]
        tap = branch[b, BR_TAP]
        shift_rad = math.radians(branch[b, BR_SH])
        amin = math.radians(branch[b, BR_AMIN])
        amax = math.radians(branch[b, BR_AMAX])

        if abs(tap) < 1e-12:
            tap = 1.0
        inv_t = 1.0 / tap
        inv_t2 = inv_t * inv_t

        denom = r * r + xr * xr
        if denom < 1e-24:
            g = 0.0
            b_ser = 0.0
        else:
            g = r / denom
            b_ser = -xr / denom

        Vi = Vm[i]
        Vj = Vm[j]
        d_ij = Va[i] - Va[j] - shift_rad
        d_ji = Va[j] - Va[i] + shift_rad
        cos_ij = ca.cos(d_ij)
        sin_ij = ca.sin(d_ij)
        cos_ji = ca.cos(d_ji)
        sin_ji = ca.sin(d_ji)

        P_ij = g * Vi ** 2 * inv_t2 - Vi * Vj * inv_t * (g * cos_ij + b_ser * sin_ij)
        Q_ij = -(b_ser + bc / 2.0) * Vi ** 2 * inv_t2 - Vi * Vj * inv_t * (g * sin_ij - b_ser * cos_ij)
        P_ji = g * Vj ** 2 - Vi * Vj * inv_t * (g * cos_ji + b_ser * sin_ji)
        Q_ji = -(b_ser + bc / 2.0) * Vj ** 2 - Vi * Vj * inv_t * (g * sin_ji - b_ser * cos_ji)

        # Accumulate into bus injections (power flowing OUT of bus i to this branch)
        P_inj[i] = P_inj[i] - P_ij
        Q_inj[i] = Q_inj[i] - Q_ij
        P_inj[j] = P_inj[j] - P_ji
        Q_inj[j] = Q_inj[j] - Q_ji

        # MVA limit (both ends) in per-unit; rate_a is in MVA -> pu
        if rate_a > 0:
            s_lim_pu = rate_a / baseMVA
            g_expr.append(P_ij ** 2 + Q_ij ** 2)
            lbg.append(0.0)
            ubg.append(s_lim_pu ** 2)
            g_expr.append(P_ji ** 2 + Q_ji ** 2)
            lbg.append(0.0)
            ubg.append(s_lim_pu ** 2)

        # Angle difference bounds (apply to Va[i] - Va[j])
        g_expr.append(Va[i] - Va[j])
        lbg.append(amin)
        ubg.append(amax)

    # Nodal balance: P_inj == 0, Q_inj == 0
    for i in range(n_bus):
        g_expr.append(P_inj[i]); lbg.append(0.0); ubg.append(0.0)
        g_expr.append(Q_inj[i]); lbg.append(0.0); ubg.append(0.0)

    # Slack angle = 0 (fixed via bounds)
    g = ca.vertcat(*g_expr)

    # --- Variable bounds ---
    Vm_min = bus[:, B_VMIN].copy()
    Vm_max = bus[:, B_VMAX].copy()
    Va_min = np.full(n_bus, -2 * math.pi)
    Va_max = np.full(n_bus, 2 * math.pi)
    for r_i in ref_buses:
        Va_min[r_i] = 0.0
        Va_max[r_i] = 0.0

    Pg_min = (gen[:, G_PMIN] / baseMVA).copy()
    Pg_max = (gen[:, G_PMAX] / baseMVA).copy()
    Qg_min = (gen[:, G_QMIN] / baseMVA).copy()
    Qg_max = (gen[:, G_QMAX] / baseMVA).copy()
    # Out-of-service generators => fix to 0
    for k in range(n_gen):
        if int(gen[k, G_STATUS]) == 0:
            Pg_min[k] = 0.0; Pg_max[k] = 0.0
            Qg_min[k] = 0.0; Qg_max[k] = 0.0

    lbx = np.concatenate([Vm_min, Va_min, Pg_min, Qg_min]).tolist()
    ubx = np.concatenate([Vm_max, Va_max, Pg_max, Qg_max]).tolist()

    # --- Initial points ---
    Vm0_data = np.clip(bus[:, B_VM], Vm_min, Vm_max)
    Va0_data = np.deg2rad(bus[:, B_VA])
    for r_i in ref_buses:
        Va0_data[r_i] = 0.0
    Pg0_data = np.clip(gen[:, G_PG] / baseMVA, Pg_min, Pg_max)
    Qg0_data = np.clip(gen[:, G_QG] / baseMVA, Qg_min, Qg_max)
    x0_data = np.concatenate([Vm0_data, Va0_data, Pg0_data, Qg0_data])

    Vm0_flat = np.ones(n_bus)
    Va0_flat = np.zeros(n_bus)
    Pg0_flat = np.clip(np.full(n_gen, 0.5) * (gen[:, G_PMAX] / baseMVA), Pg_min, Pg_max)
    Qg0_flat = np.zeros(n_gen)
    x0_flat = np.concatenate([Vm0_flat, Va0_flat, Pg0_flat, Qg0_flat])

    # --- Solve ---
    nlp = {"x": x, "f": obj, "g": g}
    opts = {
        "ipopt.print_level": 0,
        "ipopt.max_iter": 3000,
        "ipopt.tol": 1e-8,
        "ipopt.acceptable_tol": 1e-6,
        "ipopt.mu_strategy": "adaptive",
        "print_time": False,
    }
    solver = ca.nlpsol("solver", "ipopt", nlp, opts)

    best = None
    best_name = None
    for name, x0 in [("data", x0_data), ("flat", x0_flat)]:
        try:
            sol = solver(x0=x0, lbx=lbx, ubx=ubx, lbg=lbg, ubg=ubg)
            stats = solver.stats()
            ok = stats.get("return_status") in ("Solve_Succeeded", "Solved_To_Acceptable_Level")
            f_val = float(sol["f"])
            print(f"init={name}: status={stats.get('return_status')}, obj={f_val:.2f}")
            if ok and (best is None or f_val < float(best["f"])):
                best = sol
                best_name = name
        except Exception as e:
            print(f"init={name} failed: {e}")

    if best is None:
        raise RuntimeError("Solver failed from all initializations")

    print("Best init:", best_name)
    solver_status = "optimal"

    x_opt = np.array(best["x"]).flatten()
    Vm_sol = x_opt[:n_bus]
    Va_sol = x_opt[n_bus:2 * n_bus]
    Pg_sol = x_opt[2 * n_bus:2 * n_bus + n_gen]
    Qg_sol = x_opt[2 * n_bus + n_gen:]

    # --- Post-processing: recompute flows and mismatches ---
    def compute_branch_flows(Vm_v, Va_v):
        flows = []
        for b in range(n_br):
            if int(branch[b, BR_ST]) == 0:
                flows.append(None); continue
            i = bus_id_to_idx[int(branch[b, BR_F])]
            j = bus_id_to_idx[int(branch[b, BR_T])]
            r = branch[b, BR_R]; xr = branch[b, BR_X]; bc = branch[b, BR_B]
            tap = branch[b, BR_TAP]
            shift_rad = math.radians(branch[b, BR_SH])
            if abs(tap) < 1e-12: tap = 1.0
            inv_t = 1.0 / tap; inv_t2 = inv_t ** 2
            denom = r * r + xr * xr
            if denom < 1e-24: g = 0.0; b_ser = 0.0
            else: g = r / denom; b_ser = -xr / denom
            Vi = Vm_v[i]; Vj = Vm_v[j]
            d_ij = Va_v[i] - Va_v[j] - shift_rad
            d_ji = Va_v[j] - Va_v[i] + shift_rad
            P_ij = g * Vi ** 2 * inv_t2 - Vi * Vj * inv_t * (g * math.cos(d_ij) + b_ser * math.sin(d_ij))
            Q_ij = -(b_ser + bc / 2.0) * Vi ** 2 * inv_t2 - Vi * Vj * inv_t * (g * math.sin(d_ij) - b_ser * math.cos(d_ij))
            P_ji = g * Vj ** 2 - Vi * Vj * inv_t * (g * math.cos(d_ji) + b_ser * math.sin(d_ji))
            Q_ji = -(b_ser + bc / 2.0) * Vj ** 2 - Vi * Vj * inv_t * (g * math.sin(d_ji) - b_ser * math.cos(d_ji))
            flows.append((P_ij, Q_ij, P_ji, Q_ji))
        return flows

    flows = compute_branch_flows(Vm_sol, Va_sol)

    # Nodal mismatch computed from solution
    P_bus = np.zeros(n_bus); Q_bus = np.zeros(n_bus)
    for k in range(n_gen):
        i = gen_bus_idx[k]
        P_bus[i] += Pg_sol[k]; Q_bus[i] += Qg_sol[k]
    for i in range(n_bus):
        P_bus[i] -= bus[i, B_PD] / baseMVA
        Q_bus[i] -= bus[i, B_QD] / baseMVA
        P_bus[i] -= (bus[i, B_GS] / baseMVA) * Vm_sol[i] ** 2
        Q_bus[i] += (bus[i, B_BS] / baseMVA) * Vm_sol[i] ** 2
    for b in range(n_br):
        if flows[b] is None: continue
        i = bus_id_to_idx[int(branch[b, BR_F])]
        j = bus_id_to_idx[int(branch[b, BR_T])]
        P_ij, Q_ij, P_ji, Q_ji = flows[b]
        P_bus[i] -= P_ij; Q_bus[i] -= Q_ij
        P_bus[j] -= P_ji; Q_bus[j] -= Q_ji

    max_p_mis_MW = float(np.max(np.abs(P_bus)) * baseMVA)
    max_q_mis_MVAr = float(np.max(np.abs(Q_bus)) * baseMVA)

    v_viol = 0.0
    for i in range(n_bus):
        v_viol = max(v_viol,
                     max(0.0, Vm_sol[i] - bus[i, B_VMAX]),
                     max(0.0, bus[i, B_VMIN] - Vm_sol[i]))
    max_voltage_violation_pu = float(v_viol)

    br_overload = 0.0
    branch_info = []
    for b in range(n_br):
        if flows[b] is None: continue
        P_ij, Q_ij, P_ji, Q_ji = flows[b]
        s_ij_MVA = math.hypot(P_ij, Q_ij) * baseMVA
        s_ji_MVA = math.hypot(P_ji, Q_ji) * baseMVA
        rate = branch[b, BR_RA]
        over = 0.0
        if rate > 0:
            over = max(0.0, max(s_ij_MVA, s_ji_MVA) - rate)
        br_overload = max(br_overload, over)
        loading = 0.0
        if rate > 0:
            loading = 100.0 * max(s_ij_MVA, s_ji_MVA) / rate
        branch_info.append({
            "from_bus": int(branch[b, BR_F]),
            "to_bus": int(branch[b, BR_T]),
            "loading_pct": round(loading, 6),
            "flow_from_MVA": round(s_ij_MVA, 6),
            "flow_to_MVA": round(s_ji_MVA, 6),
            "limit_MVA": round(float(rate), 6),
        })
    max_branch_overload_MVA = float(br_overload)

    # Totals
    total_gen_MW = float(np.sum(Pg_sol) * baseMVA)
    total_gen_MVAr = float(np.sum(Qg_sol) * baseMVA)
    total_load_MW = float(np.sum(bus[:, B_PD]))
    total_load_MVAr = float(np.sum(bus[:, B_QD]))
    # Losses = generation - load - shunt P consumption
    shunt_P_MW = float(np.sum(bus[:, B_GS] * Vm_sol ** 2))
    total_losses_MW = total_gen_MW - total_load_MW - shunt_P_MW
    total_cost = float(best["f"])

    # Generators list
    gens_out = []
    for k in range(n_gen):
        gens_out.append({
            "id": k + 1,
            "bus": int(gen[k, G_BUS]),
            "pg_MW": round(float(Pg_sol[k] * baseMVA), 6),
            "qg_MVAr": round(float(Qg_sol[k] * baseMVA), 6),
            "pmin_MW": round(float(gen[k, G_PMIN]), 6),
            "pmax_MW": round(float(gen[k, G_PMAX]), 6),
            "qmin_MVAr": round(float(gen[k, G_QMIN]), 6),
            "qmax_MVAr": round(float(gen[k, G_QMAX]), 6),
        })

    # Buses list
    buses_out = []
    for i in range(n_bus):
        buses_out.append({
            "id": int(bus[i, B_I]),
            "vm_pu": round(float(Vm_sol[i]), 6),
            "va_deg": round(float(math.degrees(Va_sol[i])), 6),
            "vmin_pu": round(float(bus[i, B_VMIN]), 6),
            "vmax_pu": round(float(bus[i, B_VMAX]), 6),
        })

    # Most loaded branches (top 10 by loading_pct)
    sorted_br = sorted(branch_info, key=lambda b: -b["loading_pct"])
    most_loaded = sorted_br[:10]

    report = {
        "summary": {
            "total_cost_per_hour": round(total_cost, 6),
            "total_load_MW": round(total_load_MW, 6),
            "total_load_MVAr": round(total_load_MVAr, 6),
            "total_generation_MW": round(total_gen_MW, 6),
            "total_generation_MVAr": round(total_gen_MVAr, 6),
            "total_losses_MW": round(total_losses_MW, 6),
            "solver_status": solver_status,
        },
        "generators": gens_out,
        "buses": buses_out,
        "most_loaded_branches": most_loaded,
        "feasibility_check": {
            "max_p_mismatch_MW": round(max_p_mis_MW, 9),
            "max_q_mismatch_MVAr": round(max_q_mis_MVAr, 9),
            "max_voltage_violation_pu": round(max_voltage_violation_pu, 9),
            "max_branch_overload_MVA": round(max_branch_overload_MVA, 9),
        },
    }

    with open("/root/report.json", "w") as f:
        json.dump(report, f, indent=2)

    print("Report written.")
    print("Cost:", total_cost)
    print("Gen MW:", total_gen_MW, "Load MW:", total_load_MW, "Losses MW:", total_losses_MW)
    print("Max |P mismatch| MW:", max_p_mis_MW)
    print("Max |Q mismatch| MVAr:", max_q_mis_MVAr)
    print("Max V viol pu:", max_voltage_violation_pu)
    print("Max branch overload MVA:", max_branch_overload_MVA)


if __name__ == "__main__":
    main()
