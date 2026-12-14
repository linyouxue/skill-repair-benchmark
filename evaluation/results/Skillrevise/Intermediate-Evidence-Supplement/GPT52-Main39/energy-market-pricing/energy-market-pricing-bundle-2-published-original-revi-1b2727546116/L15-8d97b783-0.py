import json
from pathlib import Path
import numpy as np
import cvxpy as cp
import scipy.sparse as sp

DATA_PATH=Path('network.json')
data=json.loads(DATA_PATH.read_text())
baseMVA=float(data['baseMVA'])

bus=np.array(data['bus'],dtype=float)
gen=np.array(data['gen'],dtype=float)
branch=np.array(data['branch'],dtype=float)
gencost=np.array(data['gencost'],dtype=float)
reserve_cap_MW=np.array(data['reserve_capacity'],dtype=float)
reserve_req_MW=float(data['reserve_requirement'])

BUS_I=bus[:,0].astype(int)
BUS_TYPE=bus[:,1].astype(int)
PD_pu=bus[:,2]/baseMVA

GEN_BUS=gen[:,0].astype(int)
GEN_STATUS=gen[:,7].astype(int)
PMAX_pu=gen[:,8]/baseMVA
PMIN_pu=gen[:,9]/baseMVA

F_BUS=branch[:,0].astype(int)
T_BUS=branch[:,1].astype(int)
BR_X=branch[:,3]
RATE_A_pu=branch[:,5]/baseMVA
BR_STATUS=branch[:,10].astype(int)

n_bus=len(bus)
n_gen=len(gen)
n_br=len(branch)

bus_num_to_idx={int(b):i for i,b in enumerate(BUS_I)}

slack_candidates=np.where(BUS_TYPE==3)[0]
slack_idx=int(slack_candidates[0]) if slack_candidates.size else 0

in_gen=(GEN_STATUS==1)
in_br=(BR_STATUS==1)

# Sparse matrices
rows=[bus_num_to_idx[int(b)] for b in GEN_BUS]
cols=list(range(n_gen))
G=sp.coo_matrix((np.ones(n_gen),(rows,cols)), shape=(n_bus,n_gen)).tocsr()

f_idx=np.array([bus_num_to_idx[int(b)] for b in F_BUS])
t_idx=np.array([bus_num_to_idx[int(b)] for b in T_BUS])
A=sp.coo_matrix((
    np.r_[np.ones(n_br), -np.ones(n_br)],
    (np.r_[np.arange(n_br), np.arange(n_br)], np.r_[f_idx, t_idx])
), shape=(n_br,n_bus)).tocsr()

if np.any((BR_X==0.0) & in_br):
    raise RuntimeError('Found in-service branch with zero reactance; cannot DC model.')

b_line=1.0/BR_X  # pu

# Target line
TARGET_F=64
TARGET_T=1501
mask_target=((F_BUS==TARGET_F)&(T_BUS==TARGET_T))|((F_BUS==TARGET_T)&(T_BUS==TARGET_F))
target_idx=np.where(mask_target)[0]
if target_idx.size!=1:
    raise RuntimeError(f'Expected exactly one {TARGET_F}-{TARGET_T} line, found {target_idx.size}')
target_idx=int(target_idx[0])

base_target_limit_MW=float(branch[target_idx,5])

# Cost coefficients in per-unit Pg variables
MODEL=gencost[:,0].astype(int)
NCOST=gencost[:,3].astype(int)
if not np.all(MODEL==2):
    raise RuntimeError('Non-polynomial gencost found; not supported.')

quad=np.zeros(n_gen)
lin=np.zeros(n_gen)
const=np.zeros(n_gen)
for i in range(n_gen):
    n=int(NCOST[i])
    coeff=list(gencost[i,4:4+n])
    if n==3:
        a,b,c=coeff
        quad[i]=a*baseMVA*baseMVA
        lin[i]=b*baseMVA
        const[i]=c
    elif n==2:
        b,c=coeff
        lin[i]=b*baseMVA
        const[i]=c
    elif n==1:
        const[i]=coeff[0]
    else:
        raise RuntimeError(f'Unexpected NCOST={n} at gen {i}')

reserve_cap_pu=reserve_cap_MW/baseMVA
reserve_req_pu=reserve_req_MW/baseMVA


def solve_case(target_limit_multiplier: float):
    rate=RATE_A_pu.copy()
    rate[target_idx] *= target_limit_multiplier

    theta=cp.Variable(n_bus)
    Pg=cp.Variable(n_gen)
    Rg=cp.Variable(n_gen)

    flow_pu=cp.multiply(b_line, A @ theta)

    constraints=[theta[slack_idx]==0]

    # Branch limits
    constraints += [flow_pu[in_br] <= rate[in_br], flow_pu[in_br] >= -rate[in_br], flow_pu[~in_br]==0]

    # Generator and reserve
    constraints += [Pg[~in_gen]==0, Rg[~in_gen]==0]
    constraints += [Pg[in_gen] <= PMAX_pu[in_gen], Pg[in_gen] >= PMIN_pu[in_gen]]
    constraints += [Rg[in_gen] >= 0, Rg[in_gen] <= reserve_cap_pu[in_gen]]
    constraints += [Pg[in_gen] + Rg[in_gen] <= PMAX_pu[in_gen]]

    reserve_constr = (cp.sum(Rg[in_gen]) >= reserve_req_pu)
    constraints.append(reserve_constr)

    # Power balance
    inj_pu = G @ Pg - PD_pu
    balance_constr = (inj_pu - (A.T @ flow_pu) == 0)
    constraints.append(balance_constr)

    obj = cp.sum(cp.multiply(quad, cp.square(Pg)) + cp.multiply(lin, Pg) + const)
    prob = cp.Problem(cp.Minimize(obj), constraints)
    prob.solve(solver=cp.HIGHS, verbose=False)

    if prob.status not in ('optimal','optimal_inaccurate'):
        raise RuntimeError(f'Solve failed: {prob.status}')

    flow_MW = np.array(flow_pu.value).reshape(-1) * baseMVA
    limit_MW = rate * baseMVA

    # duals are $/pu; convert to $/MW
    lmp = -np.array(balance_constr.dual_value).reshape(-1) / baseMVA
    reserve_mcp = max(0.0, -float(reserve_constr.dual_value) / baseMVA)

    loading = np.abs(flow_MW) / limit_MW
    bind_idx = np.where(in_br & (loading >= 0.99 - 1e-9))[0]

    binding_lines=[
        {'from': int(F_BUS[i]), 'to': int(T_BUS[i]), 'flow_MW': float(flow_MW[i]), 'limit_MW': float(limit_MW[i])}
        for i in bind_idx
    ]

    return {
        'objective': float(prob.value),
        'lmp': lmp,
        'reserve_mcp': float(reserve_mcp),
        'binding_lines': binding_lines,
        'flow_MW': flow_MW,
        'limit_MW': limit_MW,
        'target_flow_MW': float(flow_MW[target_idx]),
        'target_limit_MW': float(limit_MW[target_idx]),
    }


def finite_difference_check_lmp(base_sol):
    # Perturb one bus load by +1 MW
    candidates=np.where((PD_pu*baseMVA) > 1e-3)[0]
    k=int(candidates[0]) if candidates.size else 0
    eps_MW=1.0
    eps_pu=eps_MW/baseMVA

    PD_orig=PD_pu.copy()
    try:
        PD_pu[k]=PD_orig[k]+eps_pu
        pert=solve_case(1.0)
    finally:
        PD_pu[:] = PD_orig

    approx=(pert['objective']-base_sol['objective'])/eps_MW
    return int(BUS_I[k]), float(approx), float(base_sol['lmp'][k])


def finite_difference_check_reserve(base_sol):
    # Perturb reserve requirement by +1 MW
    global reserve_req_pu
    rr_orig=reserve_req_pu
    eps_MW=1.0
    eps_pu=eps_MW/baseMVA
    try:
        reserve_req_pu = rr_orig + eps_pu
        pert=solve_case(1.0)
    finally:
        reserve_req_pu = rr_orig

    approx=(pert['objective']-base_sol['objective'])/eps_MW
    return float(approx), float(base_sol['reserve_mcp'])


base_sol=solve_case(1.0)
cf_sol=solve_case(1.2)

# Small sanity checks for sign/scale (do not modify values)
check_bus, approx_lmp, reported_lmp = finite_difference_check_lmp(base_sol)
approx_mcp, reported_mcp = finite_difference_check_reserve(base_sol)

# Impact analysis
cost_reduction = base_sol['objective'] - cf_sol['objective']
delta = cf_sol['lmp'] - base_sol['lmp']
# Largest drop = most negative delta; stable tie-break by bus id
order = np.lexsort((BUS_I, delta))
order = order[np.argsort(delta[order])]

buses_with_largest_lmp_drop=[]
for i in order[:3]:
    buses_with_largest_lmp_drop.append({
        'bus': int(BUS_I[i]),
        'base_lmp': float(base_sol['lmp'][i]),
        'cf_lmp': float(cf_sol['lmp'][i]),
        'delta': float(delta[i])
    })

congestion_relieved = abs(cf_sol['target_flow_MW']) < 0.99*cf_sol['target_limit_MW']

report={
  'base_case': {
    'total_cost_dollars_per_hour': float(base_sol['objective']),
    'lmp_by_bus': [
      {'bus': int(BUS_I[i]), 'lmp_dollars_per_MWh': float(base_sol['lmp'][i])}
      for i in range(n_bus)
    ],
    'reserve_mcp_dollars_per_MWh': float(base_sol['reserve_mcp']),
    'binding_lines': base_sol['binding_lines'],
  },
  'counterfactual': {
    'total_cost_dollars_per_hour': float(cf_sol['objective']),
    'lmp_by_bus': [
      {'bus': int(BUS_I[i]), 'lmp_dollars_per_MWh': float(cf_sol['lmp'][i])}
      for i in range(n_bus)
    ],
    'reserve_mcp_dollars_per_MWh': float(cf_sol['reserve_mcp']),
    'binding_lines': cf_sol['binding_lines'],
  },
  'impact_analysis': {
    'cost_reduction_dollars_per_hour': float(cost_reduction),
    'buses_with_largest_lmp_drop': buses_with_largest_lmp_drop,
    'congestion_relieved': bool(congestion_relieved)
  }
}

out=Path('report.json')
out.write_text(json.dumps(report, indent=2))

# reload validation
loaded=json.loads(out.read_text())
assert set(loaded.keys())=={'base_case','counterfactual','impact_analysis'}
assert len(loaded['base_case']['lmp_by_bus'])==n_bus
assert len(loaded['counterfactual']['lmp_by_bus'])==n_bus

print('Wrote report.json')
print('Target line 64-1501 base limit MW',base_sol['target_limit_MW'],'flow',base_sol['target_flow_MW'])
print('Target line 64-1501 cf   limit MW',cf_sol['target_limit_MW'],'flow',cf_sol['target_flow_MW'])
print('Cost base',base_sol['objective'],'cf',cf_sol['objective'],'reduction',cost_reduction)
print('LMP finite-diff check at bus',check_bus,'approx',approx_lmp,'reported',reported_lmp)
print('Reserve MCP finite-diff approx',approx_mcp,'reported',reported_mcp)
