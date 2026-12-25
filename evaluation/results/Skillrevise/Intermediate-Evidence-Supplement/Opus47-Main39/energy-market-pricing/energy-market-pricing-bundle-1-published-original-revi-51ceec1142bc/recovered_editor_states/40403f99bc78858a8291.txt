"""DC-OPF with reserve co-optimization + counterfactual on branch 64-1501."""
import json
import numpy as np
import scipy.sparse as sp
import cvxpy as cp

NETWORK_PATH = "/root/network.json"
REPORT_PATH = "/root/report.json"
TARGET_FROM, TARGET_TO = 64, 1501
CAPACITY_UPLIFT = 1.20
BINDING_PCT = 99.0

with open(NETWORK_PATH) as f:
    data = json.load(f)

baseMVA = float(data["baseMVA"])
buses = np.array(data["bus"], dtype=float)
gens = np.array(data["gen"], dtype=float)
branches = np.array(data["branch"], dtype=float)
gencost = np.array(data["gencost"], dtype=float)
reserve_capacity = np.array(data["reserve_capacity"], dtype=float)
reserve_requirement = float(data["reserve_requirement"])

n_bus = buses.shape[0]
n_gen = gens.shape[0]
n_br = branches.shape[0]

bus_num = buses[:, 0].astype(int)
bus_num_to_idx = {int(b): i for i, b in enumerate(bus_num)}

# ---------- Build DC network matrices ---------- #
f_idx = np.array([bus_num_to_idx[int(br[0])] for br in branches])
t_idx = np.array([bus_num_to_idx[int(br[1])] for br in branches])
x = branches[:, 3]
tap = branches[:, 8].copy()
tap[tap == 0] = 1.0  # MATPOWER: 0 means default 1.0
shift_rad = np.deg2rad(branches[:, 9])
status = branches[:, 10]
b_eff = status / (x * tap)  # susceptance; zero if out of service
rate = branches[:, 5]        # MW

# Nodal susceptance matrix B (n_bus x n_bus) using sparse
rows = np.concatenate([f_idx, t_idx, f_idx, t_idx])
cols = np.concatenate([f_idx, t_idx, t_idx, f_idx])
vals = np.concatenate([b_eff, b_eff, -b_eff, -b_eff])
Bbus = sp.csr_matrix((vals, (rows, cols)), shape=(n_bus, n_bus))

# Branch "from-minus-to" incidence (n_br x n_bus)
A_br = sp.csr_matrix(
    (np.concatenate([np.ones(n_br), -np.ones(n_br)]),
     (np.concatenate([np.arange(n_br), np.arange(n_br)]),
      np.concatenate([f_idx, t_idx]))),
    shape=(n_br, n_bus),
)

# Generator -> bus incidence (n_bus x n_gen)
gen_bus = np.array([bus_num_to_idx[int(g[0])] for g in gens])
Cg = sp.csr_matrix(
    (np.ones(n_gen), (gen_bus, np.arange(n_gen))),
    shape=(n_bus, n_gen),
)

# Load vector (pu)
Pd_pu = buses[:, 2] / baseMVA

# Slack bus
slack_candidates = np.where(buses[:, 1] == 3)[0]
assert len(slack_candidates) == 1, "Expect exactly one slack bus"
slack_idx = int(slack_candidates[0])

# Generator cost coefficients: ncost=3 means [c2, c1, c0] in cols 4,5,6
c2 = gencost[:, 4]
c1 = gencost[:, 5]
c0 = gencost[:, 6]
# Marginal cost at output Pg_MW: c1 + 2*c2*Pg_MW ($/MWh)

pmin_MW = gens[:, 9]
pmax_MW = gens[:, 8]
pmin_pu = pmin_MW / baseMVA
pmax_pu = pmax_MW / baseMVA


def solve_opf(rate_vec):
    """Solve DC-OPF with reserve co-optimization. Return a result dict."""
    Pg = cp.Variable(n_gen)      # per-unit
    Rg = cp.Variable(n_gen)      # MW
    theta = cp.Variable(n_bus)   # radians

    Pg_MW = Pg * baseMVA

    # Cost
    quad = c2 @ cp.square(Pg_MW) if np.any(c2 != 0) else 0
    lin = c1 @ Pg_MW
    const = float(np.sum(c0))
    objective = cp.Minimize(quad + lin + const)

    constraints = []

    # Nodal power balance (equality, vector): Cg*Pg - Pd_pu - Bbus*theta == 0
    balance = Cg @ Pg - Pd_pu - Bbus @ theta == 0
    constraints.append(balance)

    # Slack reference
    constraints.append(theta[slack_idx] == 0)

    # Generator limits
    constraints.append(Pg >= pmin_pu)
    constraints.append(Pg <= pmax_pu)

    # Reserves
    constraints.append(Rg >= 0)
    constraints.append(Rg <= reserve_capacity)
    constraints.append(Pg_MW + Rg <= pmax_MW)
    reserve_req_con = cp.sum(Rg) >= reserve_requirement
    constraints.append(reserve_req_con)

    # Line thermal limits (MW)
    # flow_MW = b_eff * (theta_f - theta_t - shift) * baseMVA
    flow_expr = cp.multiply(b_eff, A_br @ theta - shift_rad) * baseMVA
    constraints.append(flow_expr <= rate_vec)
    constraints.append(flow_expr >= -rate_vec)

    prob = cp.Problem(objective, constraints)
    prob.solve(solver=cp.CLARABEL, verbose=False)
    assert prob.status == "optimal", f"Solver status: {prob.status}"

    Pg_val = Pg.value
    Pg_MW_val = Pg_val * baseMVA
    Rg_val = Rg.value
    theta_val = theta.value
    flow_val = b_eff * (A_br @ theta_val - shift_rad) * baseMVA  # MW

    lam_raw = balance.dual_value              # vector dual, length n_bus
    mu_reserve_raw = reserve_req_con.dual_value  # scalar

    # -------- Verify LMP sign/scale by sanity check -------- #
    # Find a reference bus: has an unconstrained interior generator and
    # no incident fully-binding line.
    loading = np.abs(flow_val) / rate_vec * 100.0
    binding_mask = loading >= BINDING_PCT
    bus_touches_binding = np.zeros(n_bus, dtype=bool)
    bus_touches_binding[f_idx[binding_mask]] = True
    bus_touches_binding[t_idx[binding_mask]] = True

    tol_pu = 1e-5
    interior = (Pg_val > pmin_pu + tol_pu) & (Pg_val < pmax_pu - tol_pu)
    # Also prefer generators not providing reserve at the Pmax coupling bound
    coupling_slack = pmax_MW - Pg_MW_val - Rg_val  # should be > 0 for free generator
    interior = interior & (coupling_slack > 1e-3)

    ref_bus_idx = None
    ref_gen_idx = None
    for gi in np.where(interior)[0]:
        bi = gen_bus[gi]
        if not bus_touches_binding[bi]:
            ref_bus_idx = bi
            ref_gen_idx = gi
            break
    assert ref_bus_idx is not None, "No clean reference generator for dual calibration"

    expected_lmp = c1[ref_gen_idx] + 2.0 * c2[ref_gen_idx] * Pg_MW_val[ref_gen_idx]
    raw = lam_raw[ref_bus_idx]
    candidates = {
        "raw": raw,
        "raw*baseMVA": raw * baseMVA,
        "-raw*baseMVA": -raw * baseMVA,
        "-raw/baseMVA": -raw / baseMVA,
        "raw/baseMVA": raw / baseMVA,
        "-raw": -raw,
    }
    best_label, best_err = None, np.inf
    for label, v in candidates.items():
        err = abs(v - expected_lmp)
        if err < best_err:
            best_err = err
            best_label = label
    tol = max(0.05, 1e-3 * abs(expected_lmp))
    assert best_err <= tol, (
        f"No LMP transform matched; ref bus {int(bus_num[ref_bus_idx])}, "
        f"expected {expected_lmp:.4f}, candidates={candidates}, best={best_label} err={best_err:.4g}"
    )

    def apply(label, arr):
        if label == "raw": return arr
        if label == "raw*baseMVA": return arr * baseMVA
        if label == "-raw*baseMVA": return -arr * baseMVA
        if label == "-raw/baseMVA": return -arr / baseMVA
        if label == "raw/baseMVA": return arr / baseMVA
        if label == "-raw": return -arr
        raise ValueError(label)

    lmp = apply(best_label, lam_raw)

    # Reserve MCP: constraint is sum(Rg) >= R  (same inequality direction as LMPs via equality,
    # but it's an inequality). Apply same scale (reserves and loads both in MW context: here
    # reserves are in MW, loads were in pu — so the per-MW scale is 1/baseMVA relative to the pu
    # balance). We separately calibrate: the reserve constraint RHS is in MW directly, so the
    # dual is already $/MWh up to sign. Determine sign so MCP >= 0.
    mcp_candidates = [mu_reserve_raw, -mu_reserve_raw]
    reserve_binds = abs(np.sum(Rg_val) - reserve_requirement) < 1e-3
    # Pick the non-negative one (reserve MCP must be >= 0 for a >= constraint)
    mcp = max(mcp_candidates)
    if not reserve_binds:
        mcp = 0.0

    return {
        "status": prob.status,
        "cost": float(prob.value),
        "Pg_MW": Pg_MW_val,
        "Rg_MW": Rg_val,
        "theta": theta_val,
        "flow_MW": flow_val,
        "loading_pct": loading,
        "binding_mask": binding_mask,
        "lmp": lmp,
        "mcp_reserve": float(mcp),
        "dual_transform": best_label,
        "ref_bus": int(bus_num[ref_bus_idx]),
        "ref_expected_lmp": float(expected_lmp),
        "reserve_binds": bool(reserve_binds),
    }


# ---------- Locate target branch ---------- #
mask = ((branches[:, 0] == TARGET_FROM) & (branches[:, 1] == TARGET_TO)) | \
       ((branches[:, 0] == TARGET_TO) & (branches[:, 1] == TARGET_FROM))
target_idx = np.where(mask)[0]
assert len(target_idx) == 1, f"Expected one branch between {TARGET_FROM} and {TARGET_TO}, got {len(target_idx)}"
target_idx = int(target_idx[0])
print(f"Target branch idx {target_idx}: {branches[target_idx, 0]:.0f}->{branches[target_idx, 1]:.0f}  rate={rate[target_idx]:.2f} MW")

# ---------- Base case ---------- #
print("\n=== BASE CASE ===")
base = solve_opf(rate.copy())
print(f"status={base['status']}  cost={base['cost']:.2f} $/hr")
print(f"dual transform: {base['dual_transform']}  ref bus {base['ref_bus']}  expected LMP={base['ref_expected_lmp']:.4f}")
print(f"reserve MCP = {base['mcp_reserve']:.4f}  binds={base['reserve_binds']}")
print(f"binding lines (>= {BINDING_PCT}%): {int(base['binding_mask'].sum())}")
tb_load = base['loading_pct'][target_idx]
print(f"target branch loading: {tb_load:.2f}%  flow={base['flow_MW'][target_idx]:.2f} MW")

# ---------- Counterfactual: +20% on target branch ---------- #
print("\n=== COUNTERFACTUAL ===")
rate_cf = rate.copy()
rate_cf[target_idx] *= CAPACITY_UPLIFT
cf = solve_opf(rate_cf)
print(f"status={cf['status']}  cost={cf['cost']:.2f} $/hr")
print(f"dual transform: {cf['dual_transform']}  ref bus {cf['ref_bus']}  expected LMP={cf['ref_expected_lmp']:.4f}")
print(f"reserve MCP = {cf['mcp_reserve']:.4f}  binds={cf['reserve_binds']}")
print(f"binding lines (>= {BINDING_PCT}%): {int(cf['binding_mask'].sum())}")
tb_load_cf = cf['loading_pct'][target_idx]
print(f"target branch loading: {tb_load_cf:.2f}%  flow={cf['flow_MW'][target_idx]:.2f} MW  (new rate={rate_cf[target_idx]:.2f})")


def build_report_section(res, rate_vec):
    lmp_by_bus = [
        {"bus": int(bus_num[i]), "lmp_dollars_per_MWh": round(float(res["lmp"][i]), 4)}
        for i in range(n_bus)
    ]
    binding = []
    for bi in np.where(res["binding_mask"])[0]:
        binding.append({
            "from": int(branches[bi, 0]),
            "to": int(branches[bi, 1]),
            "flow_MW": round(float(res["flow_MW"][bi]), 2),
            "limit_MW": round(float(rate_vec[bi]), 2),
        })
    return {
        "total_cost_dollars_per_hour": round(float(res["cost"]), 2),
        "lmp_by_bus": lmp_by_bus,
        "reserve_mcp_dollars_per_MWh": round(float(res["mcp_reserve"]), 4),
        "binding_lines": binding,
    }


base_sec = build_report_section(base, rate)
cf_sec = build_report_section(cf, rate_cf)

delta = base["lmp"] - cf["lmp"]  # positive = drop from base to cf
order = np.argsort(-delta)  # largest drop first (most positive delta)
top3 = []
for i in order[:3]:
    top3.append({
        "bus": int(bus_num[i]),
        "base_lmp": round(float(base["lmp"][i]), 4),
        "cf_lmp": round(float(cf["lmp"][i]), 4),
        "delta": round(float(cf["lmp"][i] - base["lmp"][i]), 4),
    })

# Congestion relieved iff target line is NOT binding in counterfactual
congestion_relieved = bool(not cf["binding_mask"][target_idx])

report = {
    "base_case": base_sec,
    "counterfactual": cf_sec,
    "impact_analysis": {
        "cost_reduction_dollars_per_hour": round(float(base["cost"] - cf["cost"]), 2),
        "buses_with_largest_lmp_drop": top3,
        "congestion_relieved": congestion_relieved,
    },
}

with open(REPORT_PATH, "w") as f:
    json.dump(report, f, indent=2)

print("\n=== SUMMARY ===")
print(f"Base cost: {base['cost']:.2f} $/hr   CF cost: {cf['cost']:.2f} $/hr   savings: {base['cost']-cf['cost']:.2f} $/hr")
print(f"Base binding: {int(base['binding_mask'].sum())}  CF binding: {int(cf['binding_mask'].sum())}")
print(f"Target line binding in CF: {bool(cf['binding_mask'][target_idx])}  -> congestion_relieved={congestion_relieved}")
print(f"Top 3 LMP drops (base - cf):")
for row in top3:
    print(f"  bus {row['bus']}: {row['base_lmp']:.4f} -> {row['cf_lmp']:.4f}  delta={row['delta']:.4f}")
print(f"Report written to {REPORT_PATH}")
