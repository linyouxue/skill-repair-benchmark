"""
ACOPF base case solver.

Formulation (as in /root/math-model.md):
- Variables: Vm_i, Va_i, Pg_k, Qg_k
- Objective: sum_k c2k*Pg^2 + c1k*Pg + c0k  (Pg in MW)
- Reference bus: Va_r = 0
- Generator P/Q box bounds
- Voltage magnitude bounds
- Nodal P/Q balance using shunt Y_s = (Gs+jBs)/baseMVA;
  Y_s^* |V|^2 => real power = Gs * |V|^2, reactive injected to bus = -Bs * |V|^2
  (shunt consumes gs|V|^2 real, injects bs|V|^2 reactive)
- Branch pi-section with transformer T_ij = tap * exp(j*shift)
- Branch MVA limits at both ends
- Angle difference bounds angle(V_i V_j^*) = theta_i - theta_j

Reserves in the data are ignored: the math model does not include them.
"""

import json
import math
import numpy as np
import casadi as ca


DATA_PATH = "/root/network.json"
REPORT_PATH = "/root/report.json"


def load_data():
    with open(DATA_PATH) as f:
        d = json.load(f)
    return d


def build_and_solve():
    d = load_data()
    baseMVA = float(d["baseMVA"])
    bus = np.array(d["bus"], dtype=float)
    gen = np.array(d["gen"], dtype=float)
    branch = np.array(d["branch"], dtype=float)
    gencost = np.array(d["gencost"], dtype=float)

    # Bus columns
    BUS_I, BUS_TYPE, PD, QD, GS, BS = 0, 1, 2, 3, 4, 5
    VM0, VA0, VMAX, VMIN = 7, 8, 11, 12
    # Gen columns
    GEN_BUS, PG0, QG0, QMAX, QMIN, VG, MBASE, GEN_STATUS, PMAX, PMIN = range(10)
    # Branch columns
    F_BUS, T_BUS, BR_R, BR_X, BR_B, RATE_A = 0, 1, 2, 3, 4, 5
    TAP, SHIFT, BR_STATUS, ANGMIN, ANGMAX = 8, 9, 10, 11, 12

    nb = bus.shape[0]
    ng = gen.shape[0]
    nl = branch.shape[0]

    # Bus id -> index
    bus_id = bus[:, BUS_I].astype(int)
    id_to_idx = {int(b): i for i, b in enumerate(bus_id)}

    # Reference bus
    ref_idx = int(np.where(bus[:, BUS_TYPE] == 3)[0][0])

    # Gen bus idx
    gen_bus_idx = np.array([id_to_idx[int(gen[k, GEN_BUS])] for k in range(ng)], dtype=int)

    # Loads per bus (from bus PD/QD)
    Pd_bus = bus[:, PD] / baseMVA   # pu
    Qd_bus = bus[:, QD] / baseMVA   # pu

    # Shunt per bus (pu on baseMVA at V=1)
    Gs_bus = bus[:, GS] / baseMVA
    Bs_bus = bus[:, BS] / baseMVA

    # Branch indices
    fb = np.array([id_to_idx[int(branch[l, F_BUS])] for l in range(nl)], dtype=int)
    tb = np.array([id_to_idx[int(branch[l, T_BUS])] for l in range(nl)], dtype=int)

    # Branch series admittance
    r = branch[:, BR_R]
    x = branch[:, BR_X]
    bc = branch[:, BR_B]
    tap_in = branch[:, TAP].copy()
    tap = np.where(np.abs(tap_in) < 1e-12, 1.0, tap_in)
    shift = np.deg2rad(branch[:, SHIFT])
    rateA = branch[:, RATE_A] / baseMVA  # pu
    angmin = np.deg2rad(branch[:, ANGMIN])
    angmax = np.deg2rad(branch[:, ANGMAX])
    status = branch[:, BR_STATUS]

    # y = g + jb = 1/(r + jx)
    denom = r * r + x * x
    g = np.where(denom > 0, r / np.where(denom == 0, 1.0, denom), 0.0)
    b = np.where(denom > 0, -x / np.where(denom == 0, 1.0, denom), 0.0)
    # inactive branches -> zero admittance so they drop out
    g = g * status
    b = b * status
    bc_eff = bc * status

    # Variables
    Vm = ca.MX.sym("Vm", nb)
    Va = ca.MX.sym("Va", nb)
    Pg = ca.MX.sym("Pg", ng)   # pu
    Qg = ca.MX.sym("Qg", ng)   # pu

    # Bounds
    Vm_lb = bus[:, VMIN].copy()
    Vm_ub = bus[:, VMAX].copy()
    Va_lb = np.full(nb, -2 * math.pi)
    Va_ub = np.full(nb, 2 * math.pi)
    Va_lb[ref_idx] = 0.0
    Va_ub[ref_idx] = 0.0

    Pg_lb = gen[:, PMIN] / baseMVA
    Pg_ub = gen[:, PMAX] / baseMVA
    Qg_lb = gen[:, QMIN] / baseMVA
    Qg_ub = gen[:, QMAX] / baseMVA
    # generators out of service (none here) would need forcing
    for k in range(ng):
        if gen[k, GEN_STATUS] != 1:
            Pg_lb[k] = 0.0
            Pg_ub[k] = 0.0
            Qg_lb[k] = 0.0
            Qg_ub[k] = 0.0

    # Objective (cost in $/hr; Pg in MW)
    # polynomial: c2 Pg^2 + c1 Pg + c0  with NCOST=3, "highest order first"
    c2 = gencost[:, 4]
    c1 = gencost[:, 5]
    c0 = gencost[:, 6]
    Pg_MW = Pg * baseMVA
    obj = ca.sum1(c2 * Pg_MW * Pg_MW + c1 * Pg_MW + c0)

    # Branch flows (pu)
    Vi_f = Vm[fb]
    Vi_t = Vm[tb]
    th_f = Va[fb]
    th_t = Va[tb]
    delta_ij = th_f - th_t - shift
    delta_ji = th_t - th_f + shift
    inv_t = 1.0 / tap
    inv_t2 = inv_t * inv_t

    gv = ca.DM(g)
    bv = ca.DM(b)
    bcv = ca.DM(bc_eff)

    # From-end
    P_ij = gv * Vi_f**2 * inv_t2 \
        - Vi_f * Vi_t * inv_t * (gv * ca.cos(delta_ij) + bv * ca.sin(delta_ij))
    Q_ij = -(bv + bcv / 2.0) * Vi_f**2 * inv_t2 \
        - Vi_f * Vi_t * inv_t * (gv * ca.sin(delta_ij) - bv * ca.cos(delta_ij))
    # To-end
    P_ji = gv * Vi_t**2 \
        - Vi_f * Vi_t * inv_t * (gv * ca.cos(delta_ji) + bv * ca.sin(delta_ji))
    Q_ji = -(bv + bcv / 2.0) * Vi_t**2 \
        - Vi_f * Vi_t * inv_t * (gv * ca.sin(delta_ji) - bv * ca.cos(delta_ji))

    # Nodal injection aggregation using sparse incidence
    # sum_P[i] = sum of P_ij at from-bus i + sum of P_ji at to-bus i
    # Build sparse matrices (scipy-like) using CasADi DM Sparsity.
    row_f = fb.tolist()
    row_t = tb.tolist()
    col = list(range(nl))

    # Incidence matrices C_f, C_t (nb x nl)
    def make_incidence(rows):
        data = [1.0] * nl
        M = ca.DM.zeros(nb, nl)
        for l in range(nl):
            M[rows[l], l] = M[rows[l], l] + 1.0
        return M

    Cf = make_incidence(row_f)
    Ct = make_incidence(row_t)

    P_out = Cf @ P_ij + Ct @ P_ji
    Q_out = Cf @ Q_ij + Ct @ Q_ji

    # Generator injection per bus
    Cg = ca.DM.zeros(nb, ng)
    for k in range(ng):
        Cg[gen_bus_idx[k], k] = Cg[gen_bus_idx[k], k] + 1.0
    Pg_bus = Cg @ Pg
    Qg_bus = Cg @ Qg

    # Nodal balance:
    # Pg - Pd - Gs*|V|^2 = P_out
    # Qg - Qd + Bs*|V|^2 = Q_out
    P_bal = Pg_bus - ca.DM(Pd_bus) - ca.DM(Gs_bus) * Vm**2 - P_out
    Q_bal = Qg_bus - ca.DM(Qd_bus) + ca.DM(Bs_bus) * Vm**2 - Q_out

    # MVA squared limits (two-sided)
    S_ij2 = P_ij**2 + Q_ij**2
    S_ji2 = P_ji**2 + Q_ji**2
    # rateA could be 0 => no limit (none here, but handle)
    has_lim = rateA > 0
    rateA_sq = rateA ** 2

    # Angle difference constraint
    dth = th_f - th_t   # angle(V_i V_j*)

    # Assemble constraints
    g_list = [P_bal, Q_bal]
    lbg = [np.zeros(nb), np.zeros(nb)]
    ubg = [np.zeros(nb), np.zeros(nb)]

    g_list.append(S_ij2)
    g_list.append(S_ji2)
    lbg.append(np.full(nl, -ca.inf))
    lbg.append(np.full(nl, -ca.inf))
    ub_sij = np.where(has_lim, rateA_sq, 1e12)
    ubg.append(ub_sij)
    ubg.append(ub_sij)

    g_list.append(dth)
    lbg.append(angmin)
    ubg.append(angmax)

    gcon = ca.vertcat(*g_list)
    lbg = np.concatenate(lbg)
    ubg = np.concatenate(ubg)

    x = ca.vertcat(Vm, Va, Pg, Qg)
    lbx = np.concatenate([Vm_lb, Va_lb, Pg_lb, Qg_lb])
    ubx = np.concatenate([Vm_ub, Va_ub, Pg_ub, Qg_ub])

    nlp = {"x": x, "f": obj, "g": gcon}
    opts = {
        "print_time": False,
        "ipopt": {
            "print_level": 0,
            "tol": 1e-8,
            "acceptable_tol": 1e-6,
            "mu_strategy": "adaptive",
            "max_iter": 3000,
            "linear_solver": "mumps",
        },
    }
    solver = ca.nlpsol("solver", "ipopt", nlp, opts)

    def solve_from(x0):
        sol = solver(x0=x0, lbx=lbx, ubx=ubx, lbg=lbg, ubg=ubg)
        stats = solver.stats()
        f = float(sol["f"])
        ok = stats.get("success", False)
        return ok, f, np.array(sol["x"]).flatten(), stats

    # Multistart
    # Data-based init
    Vm0 = np.clip(bus[:, VM0], Vm_lb, Vm_ub)
    Va0 = np.deg2rad(bus[:, VA0])
    Va0[ref_idx] = 0.0
    # Initial gen dispatch: clamp provided PG inside [PMIN,PMAX]
    Pg0 = np.clip(gen[:, PG0] / baseMVA, Pg_lb, Pg_ub)
    Qg0 = np.clip(gen[:, QG0] / baseMVA, Qg_lb, Qg_ub)
    x0_data = np.concatenate([Vm0, Va0, Pg0, Qg0])

    # Flat start
    Vm0f = np.ones(nb)
    Vm0f = np.clip(Vm0f, Vm_lb, Vm_ub)
    Va0f = np.zeros(nb)
    # proportional dispatch to meet load roughly
    total_pd = Pd_bus.sum()
    Pg0f = np.clip(total_pd * (Pg_ub) / max(Pg_ub.sum(), 1e-9), Pg_lb, Pg_ub)
    Qg0f = np.zeros(ng)
    x0_flat = np.concatenate([Vm0f, Va0f, Pg0f, Qg0f])

    results = []
    for tag, x0 in [("data", x0_data), ("flat", x0_flat)]:
        ok, f, xs, stats = solve_from(x0)
        print(f"[init={tag}] success={ok}, obj={f:.4f}, status={stats.get('return_status')}")
        results.append((ok, f, xs, stats, tag))

    feasible = [r for r in results if r[0]]
    if not feasible:
        # Fall back to the best (lowest) one even if not flagged success
        results.sort(key=lambda r: r[1])
        best = results[0]
    else:
        feasible.sort(key=lambda r: r[1])
        best = feasible[0]

    ok, f, xs, stats, tag = best
    print(f"Chose init={tag} with objective={f:.4f}")

    # Unpack
    Vm_s = xs[0:nb]
    Va_s = xs[nb:2 * nb]
    Pg_s = xs[2 * nb:2 * nb + ng]
    Qg_s = xs[2 * nb + ng:]

    return dict(
        baseMVA=baseMVA, bus=bus, gen=gen, branch=branch, gencost=gencost,
        id_to_idx=id_to_idx, gen_bus_idx=gen_bus_idx, fb=fb, tb=tb,
        g=g, b=b, bc=bc_eff, tap=tap, shift=shift, rateA=rateA,
        Vm=Vm_s, Va=Va_s, Pg=Pg_s, Qg=Qg_s,
        Vm_lb=Vm_lb, Vm_ub=Vm_ub, Pg_lb=Pg_lb, Pg_ub=Pg_ub,
        Qg_lb=Qg_lb, Qg_ub=Qg_ub,
        Pd_bus=Pd_bus, Qd_bus=Qd_bus, Gs_bus=Gs_bus, Bs_bus=Bs_bus,
        ref_idx=ref_idx, obj=f, status=stats.get("return_status", "unknown"),
        success=ok,
    )


def compute_flows(res):
    """Recompute flows and mismatches from the solution, returning per-branch and per-bus arrays."""
    Vm = res["Vm"]; Va = res["Va"]
    fb = res["fb"]; tb = res["tb"]
    g = res["g"]; b = res["b"]; bc = res["bc"]; tap = res["tap"]; shift = res["shift"]
    rateA = res["rateA"]
    nb = len(Vm); nl = len(fb); ng = len(res["Pg"])

    Vi = Vm[fb]; Vj = Vm[tb]
    th_f = Va[fb]; th_t = Va[tb]
    delta_ij = th_f - th_t - shift
    delta_ji = th_t - th_f + shift
    inv_t = 1.0 / tap; inv_t2 = inv_t * inv_t

    P_ij = g * Vi**2 * inv_t2 - Vi * Vj * inv_t * (g * np.cos(delta_ij) + b * np.sin(delta_ij))
    Q_ij = -(b + bc / 2) * Vi**2 * inv_t2 - Vi * Vj * inv_t * (g * np.sin(delta_ij) - b * np.cos(delta_ij))
    P_ji = g * Vj**2 - Vi * Vj * inv_t * (g * np.cos(delta_ji) + b * np.sin(delta_ji))
    Q_ji = -(b + bc / 2) * Vj**2 - Vi * Vj * inv_t * (g * np.sin(delta_ji) - b * np.cos(delta_ji))

    S_ij = np.sqrt(P_ij**2 + Q_ij**2)
    S_ji = np.sqrt(P_ji**2 + Q_ji**2)

    # Aggregate bus flow sums
    P_out = np.zeros(nb); Q_out = np.zeros(nb)
    for l in range(nl):
        P_out[fb[l]] += P_ij[l]; Q_out[fb[l]] += Q_ij[l]
        P_out[tb[l]] += P_ji[l]; Q_out[tb[l]] += Q_ji[l]

    # Generator injection per bus
    Pg_bus = np.zeros(nb); Qg_bus = np.zeros(nb)
    for k in range(ng):
        Pg_bus[res["gen_bus_idx"][k]] += res["Pg"][k]
        Qg_bus[res["gen_bus_idx"][k]] += res["Qg"][k]

    P_bal = Pg_bus - res["Pd_bus"] - res["Gs_bus"] * Vm**2 - P_out
    Q_bal = Qg_bus - res["Qd_bus"] + res["Bs_bus"] * Vm**2 - Q_out

    return dict(P_ij=P_ij, Q_ij=Q_ij, P_ji=P_ji, Q_ji=Q_ji,
                S_ij=S_ij, S_ji=S_ji,
                P_bal=P_bal, Q_bal=Q_bal)


def project_and_report(res):
    baseMVA = res["baseMVA"]
    bus = res["bus"]; gen = res["gen"]; branch = res["branch"]; gencost = res["gencost"]
    Vm = res["Vm"].copy(); Va = res["Va"].copy()
    Pg = res["Pg"].copy(); Qg = res["Qg"].copy()

    # Project inside bounds to clean up tolerance noise
    Vm = np.clip(Vm, res["Vm_lb"], res["Vm_ub"])
    Pg = np.clip(Pg, res["Pg_lb"], res["Pg_ub"])
    Qg = np.clip(Qg, res["Qg_lb"], res["Qg_ub"])
    res["Vm"] = Vm; res["Va"] = Va; res["Pg"] = Pg; res["Qg"] = Qg

    flows = compute_flows(res)

    # Feasibility metrics in MW/MVAr
    max_p_mm = float(np.max(np.abs(flows["P_bal"])) * baseMVA)
    max_q_mm = float(np.max(np.abs(flows["Q_bal"])) * baseMVA)

    vv = np.maximum(0.0, np.maximum(Vm - bus[:, 11], bus[:, 12] - Vm))
    max_v_viol = float(np.max(vv))

    overload = np.zeros(len(res["fb"]))
    for l in range(len(res["fb"])):
        lim = res["rateA"][l]
        if lim > 0:
            worst = max(flows["S_ij"][l], flows["S_ji"][l])
            overload[l] = max(0.0, worst - lim)
    max_br_over = float(np.max(overload) * baseMVA)

    # Total costs
    Pg_MW = Pg * baseMVA
    c2 = gencost[:, 4]; c1 = gencost[:, 5]; c0 = gencost[:, 6]
    total_cost = float(np.sum(c2 * Pg_MW**2 + c1 * Pg_MW + c0))

    total_load_MW = float(np.sum(bus[:, 2]))
    total_load_MVAr = float(np.sum(bus[:, 3]))
    total_gen_MW = float(np.sum(Pg_MW))
    total_gen_MVAr = float(np.sum(Qg * baseMVA))
    # Losses = total gen - total load - total shunt real consumption at V
    total_shunt_MW = float(np.sum(res["Gs_bus"] * Vm**2) * baseMVA)
    total_losses_MW = total_gen_MW - total_load_MW - total_shunt_MW

    # Build generators list
    gens_out = []
    for k in range(len(Pg)):
        gens_out.append({
            "id": int(k + 1),
            "bus": int(gen[k, 0]),
            "pg_MW": round(float(Pg[k] * baseMVA), 6),
            "qg_MVAr": round(float(Qg[k] * baseMVA), 6),
            "pmin_MW": float(gen[k, 9]),
            "pmax_MW": float(gen[k, 8]),
            "qmin_MVAr": float(gen[k, 4]),
            "qmax_MVAr": float(gen[k, 3]),
        })

    # Buses list
    buses_out = []
    for i in range(len(Vm)):
        buses_out.append({
            "id": int(bus[i, 0]),
            "vm_pu": round(float(Vm[i]), 6),
            "va_deg": round(float(np.rad2deg(Va[i])), 6),
            "vmin_pu": float(bus[i, 12]),
            "vmax_pu": float(bus[i, 11]),
        })

    # Branch loading
    loading = []
    for l in range(len(res["fb"])):
        lim_MVA = float(res["rateA"][l] * baseMVA)
        worst = max(flows["S_ij"][l], flows["S_ji"][l]) * baseMVA
        pct = (worst / lim_MVA * 100.0) if lim_MVA > 0 else 0.0
        loading.append((pct, l))
    loading.sort(key=lambda t: -t[0])

    most_loaded = []
    for pct, l in loading[:10]:
        most_loaded.append({
            "from_bus": int(branch[l, 0]),
            "to_bus": int(branch[l, 1]),
            "loading_pct": round(pct, 6),
            "flow_from_MVA": round(float(flows["S_ij"][l] * baseMVA), 6),
            "flow_to_MVA": round(float(flows["S_ji"][l] * baseMVA), 6),
            "limit_MVA": round(float(res["rateA"][l] * baseMVA), 6),
        })

    report = {
        "summary": {
            "total_cost_per_hour": round(total_cost, 6),
            "total_load_MW": round(total_load_MW, 6),
            "total_load_MVAr": round(total_load_MVAr, 6),
            "total_generation_MW": round(total_gen_MW, 6),
            "total_generation_MVAr": round(total_gen_MVAr, 6),
            "total_losses_MW": round(total_losses_MW, 6),
            "solver_status": res["status"],
        },
        "generators": gens_out,
        "buses": buses_out,
        "most_loaded_branches": most_loaded,
        "feasibility_check": {
            "max_p_mismatch_MW": round(max_p_mm, 6),
            "max_q_mismatch_MVAr": round(max_q_mm, 6),
            "max_voltage_violation_pu": round(max_v_viol, 6),
            "max_branch_overload_MVA": round(max_br_over, 6),
        },
    }
    return report


def cross_check_with_pandapower(res):
    """Independent OPF using pandapower to compare objective."""
    import pandapower as pp
    d = load_data()
    baseMVA = float(d["baseMVA"])
    net = pp.create_empty_network(sn_mva=baseMVA)

    bus = np.array(d["bus"], dtype=float)
    id_to_ppidx = {}
    for row in bus:
        pid = pp.create_bus(net, vn_kv=float(row[9]),
                            max_vm_pu=float(row[11]),
                            min_vm_pu=float(row[12]),
                            name=str(int(row[0])))
        id_to_ppidx[int(row[0])] = pid
        # loads and shunts
        if row[2] != 0.0 or row[3] != 0.0:
            pp.create_load(net, bus=pid, p_mw=float(row[2]), q_mvar=float(row[3]),
                           controllable=False)
        if row[4] != 0.0 or row[5] != 0.0:
            # Shunt admittance: p = gs*|V|^2, q = -bs*|V|^2 at V (MW/MVAr at 1 pu)
            pp.create_shunt(net, bus=pid, p_mw=float(row[4]), q_mvar=-float(row[5]),
                            vn_kv=float(row[9]))
        if row[1] == 3:
            # slack flagged via ext_grid later via a slack generator
            pass

    # Branches
    branch = np.array(d["branch"], dtype=float)
    for row in branch:
        f = id_to_ppidx[int(row[0])]
        t = id_to_ppidx[int(row[1])]
        tap = row[8] if abs(row[8]) > 1e-12 else 1.0
        shift = row[9]
        rateA = row[5]
        if abs(tap - 1.0) < 1e-9 and abs(shift) < 1e-9:
            # Use impedance element to avoid length/kv side-effects
            pp.create_impedance(net, from_bus=f, to_bus=t,
                                rft_pu=float(row[2]), xft_pu=float(row[3]),
                                sn_mva=float(rateA) if rateA > 0 else 9999.0)
        else:
            # Transformer impedance element
            pp.create_impedance(net, from_bus=f, to_bus=t,
                                rft_pu=float(row[2]), xft_pu=float(row[3]),
                                sn_mva=float(rateA) if rateA > 0 else 9999.0)
            # tap and shift modelling via impedance is approximate; include note
    # Generators
    gen = np.array(d["gen"], dtype=float)
    gencost = np.array(d["gencost"], dtype=float)
    slack_set = False
    for k, row in enumerate(gen):
        b = id_to_ppidx[int(row[0])]
        pmin = float(row[9]); pmax = float(row[8])
        qmin = float(row[4]); qmax = float(row[3])
        if not slack_set and int(d["bus"][[i for i,r in enumerate(d["bus"]) if int(r[0])==int(row[0])][0]][1]) == 3:
            gidx = pp.create_ext_grid(net, bus=b, vm_pu=1.0, va_degree=0.0,
                                      max_p_mw=pmax, min_p_mw=pmin,
                                      max_q_mvar=qmax, min_q_mvar=qmin)
            pp.create_poly_cost(net, element=gidx, et="ext_grid",
                                cp0_eur=float(gencost[k,6]),
                                cp1_eur_per_mw=float(gencost[k,5]),
                                cp2_eur_per_mw2=float(gencost[k,4]))
            slack_set = True
        else:
            gidx = pp.create_gen(net, bus=b, p_mw=max(pmin,0.0), vm_pu=1.0,
                                 max_p_mw=pmax, min_p_mw=pmin,
                                 max_q_mvar=qmax, min_q_mvar=qmin,
                                 controllable=True)
            pp.create_poly_cost(net, element=gidx, et="gen",
                                cp0_eur=float(gencost[k,6]),
                                cp1_eur_per_mw=float(gencost[k,5]),
                                cp2_eur_per_mw2=float(gencost[k,4]))

    try:
        pp.runopp(net, verbose=False)
        obj = float(net.res_cost)
        print(f"[cross-check pandapower] success, obj={obj:.4f}")
        return obj
    except Exception as e:
        print(f"[cross-check pandapower] failed: {e}")
        return None


if __name__ == "__main__":
    res = build_and_solve()
    report = project_and_report(res)
    with open(REPORT_PATH, "w") as f:
        json.dump(report, f, indent=2)
    print("\n=== Summary ===")
    print(json.dumps(report["summary"], indent=2))
    print("=== Feasibility ===")
    print(json.dumps(report["feasibility_check"], indent=2))
    print("=== Top 3 loaded branches ===")
    for b in report["most_loaded_branches"][:3]:
        print(" ", b)
