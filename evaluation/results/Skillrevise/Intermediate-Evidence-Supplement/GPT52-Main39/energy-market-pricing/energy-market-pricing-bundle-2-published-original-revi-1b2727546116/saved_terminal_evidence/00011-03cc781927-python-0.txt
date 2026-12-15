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
reserve_cap=np.array(data['reserve_capacity'],dtype=float)
reserve_req=float(data['reserve_requirement'])

BUS_I=bus[:,0].astype(int)
BUS_TYPE=bus[:,1].astype(int)
PD=bus[:,2]

GEN_BUS=gen[:,0].astype(int)
GEN_STATUS=gen[:,7].astype(int)
PMAX=gen[:,8]
PMIN=gen[:,9]

F_BUS=branch[:,0].astype(int)
T_BUS=branch[:,1].astype(int)
BR_X=branch[:,3]
RATE_A=branch[:,5]
BR_STATUS=branch[:,10].astype(int)

n_bus=len(bus)
n_gen=len(gen)
n_br=len(branch)

bus_num_to_idx={int(b):i for i,b in enumerate(BUS_I)}

# slack bus
slack_candidates=np.where(BUS_TYPE==3)[0]
slack_idx=int(slack_candidates[0]) if slack_candidates.size else 0

# in-service masks
in_gen=(GEN_STATUS==1)
in_br=(BR_STATUS==1)

# Build sparse generator incidence G (n_bus x n_gen)
rows=[bus_num_to_idx[int(b)] for b in GEN_BUS]
cols=list(range(n_gen))
G=sp.coo_matrix((np.ones(n_gen), (rows, cols)), shape=(n_bus, n_gen)).tocsr()

# Build incidence matrix A (n_br x n_bus), oriented F->T
f_idx=np.array([bus_num_to_idx[int(b)] for b in F_BUS])
t_idx=np.array([bus_num_to_idx[int(b)] for b in T_BUS])
A=sp.coo_matrix((
    np.r_[np.ones(n_br), -np.ones(n_br)],
    (np.r_[np.arange(n_br), np.arange(n_br)], np.r_[f_idx, t_idx])
), shape=(n_br, n_bus)).tocsr()

# Susceptance in MW per radian (theta in radians)
with np.errstate(divide='ignore', invalid='ignore'):
    b_line=np.where(BR_X!=0.0, baseMVA/BR_X, 0.0)

# Ensure no zero reactance in-service lines
if np.any((BR_X==0.0) & in_br):
    raise RuntimeError('Found in-service branch with zero reactance; cannot DC model.')

# Target line index (unique)
target_f=64
target_t=1501
mask_target=((F_BUS==target_f)&(T_BUS==target_t))|((F_BUS==target_t)&(T_BUS==target_f))
target_idx=np.where(mask_target)[0]
if target_idx.size!=1:
    raise RuntimeError(f'Expected exactly one 64-1501 line, found {target_idx.size}')
target_idx=int(target_idx[0])
base_target_limit=float(RATE_A[target_idx])

# Gencost parsing (assume polynomial)
MODEL=gencost[:,0].astype(int)
NCOST=gencost[:,3].astype(int)
if not np.all(MODEL==2):
    raise RuntimeError('Non-polynomial gencost found; not supported in this solver.')

quad=np.zeros(n_gen)
lin=np.zeros(n_gen)
const=np.zeros(n_gen)
for i in range(n_gen):
    n=int(NCOST[i])
    coeff=list(gencost[i,4:4+n])
    if n==3:
        quad[i], lin[i], const[i]=coeff
    elif n==2:
        lin[i], const[i]=coeff
    elif n==1:
        const[i]=coeff[0]
    else:
        raise RuntimeError(f'Unexpected NCOST={n} at gen {i}')
if np.any(quad< -1e-12):
    raise RuntimeError('Non-convex quadratic costs detected (negative coefficient).')


def solve_case(limit_multiplier_for_target: float):
    rate=RATE_A.copy()
    rate[target_idx]=base_target_limit*limit_multiplier_for_target

    theta=cp.Variable(n_bus)
    Pg=cp.Variable(n_gen)
    Rg=cp.Variable(n_gen)

    flow=cp.multiply(b_line, A @ theta)  # MW

    constraints=[]
    # Slack
    constraints.append(theta[slack_idx]==0)

    # Branch limits (apply only for in-service branches)
    # For out-of-service, force flow = 0
    constraints.append(flow[in_br] <= rate[in_br])
    constraints.append(flow[in_br] >= -rate[in_br])
    constraints.append(flow[~in_br] == 0)

    # Generator constraints
    constraints.append(Pg[~in_gen]==0)
    constraints.append(Rg[~in_gen]==0)

    constraints.append(Pg[in_gen] <= PMAX[in_gen])
    constraints.append(Pg[in_gen] >= PMIN[in_gen])

    constraints.append(Rg[in_gen] >= 0)
    constraints.append(Rg[in_gen] <= reserve_cap[in_gen])

    # Standard capacity coupling
    constraints.append(Pg[in_gen] + Rg[in_gen] <= PMAX[in_gen])

    # System reserve requirement
    reserve_constr = (cp.sum(Rg[in_gen]) >= reserve_req)
    constraints.append(reserve_constr)

    # Power balance
    inj = G @ Pg - PD  # MW
    balance_constr = (inj - (A.T @ flow) == 0)
    constraints.append(balance_constr)

    # Objective
    obj = cp.sum(cp.multiply(quad, cp.square(Pg)) + cp.multiply(lin, Pg) + const)
    prob=cp.Problem(cp.Minimize(obj), constraints)

    prob.solve(solver=cp.OSQP, eps_abs=1e-7, eps_rel=1e-7, max_iter=200000, verbose=False)
    if prob.status not in ('optimal','optimal_inaccurate'):
        raise RuntimeError(f'Solve failed with status {prob.status}')

    theta_v=np.array(theta.value).reshape(-1)
    Pg_v=np.array(Pg.value).reshape(-1)
    Rg_v=np.array(Rg.value).reshape(-1)
    flow_v=np.array(flow.value).reshape(-1)

    # Duals -> prices (sign conventions)
    lam=np.array(balance_constr.dual_value).reshape(-1)  # likely negative
    lmp=-lam  # $/MW == $/MWh (1h interval)

    mu=float(reserve_constr.dual_value)
    reserve_mcp=max(0.0, -mu)

    # Binding lines (>=99% loading)
    loading=np.abs(flow_v)/rate
    bind_idx=np.where(in_br & (loading>=0.99 - 1e-9))[0]
    binding_lines=[
        {
            'from': int(F_BUS[i]),
            'to': int(T_BUS[i]),
            'flow_MW': float(flow_v[i]),
            'limit_MW': float(rate[i]),
        }
        for i in bind_idx
    ]

    return {
        'status': prob.status,
        'objective': float(prob.value),
        'theta': theta_v,
        'Pg': Pg_v,
        'Rg': Rg_v,
        'flow': flow_v,
        'lmp': lmp,
        'reserve_mcp': float(reserve_mcp),
        'binding_lines': binding_lines,
        'target_flow': float(flow_v[target_idx]),
        'target_limit': float(rate[target_idx]),
    }


def validate_lmp_sign(base_sol):
    # Finite-difference at a bus with nonzero load
    candidates=np.where(PD>1e-3)[0]
    k=int(candidates[0]) if candidates.size else 0
    eps=1.0

    PD_orig=PD.copy()
    try:
        # perturb load
        PD[k]=PD_orig[k]+eps
        pert=solve_case(1.0)
    finally:
        PD[:] = PD_orig

    approx=(pert['objective']-base_sol['objective'])/eps
    lmp_k=base_sol['lmp'][k]
    # If our sign is wrong, lmp_k would be ~ -approx
    if abs(lmp_k-approx) > abs((-lmp_k)-approx):
        # flip all LMPs if needed
        base_sol['lmp']*=-1
    return k, approx, base_sol['lmp'][k]


def validate_reserve_mcp_sign(base_sol):
    eps=1.0
    global reserve_req
    rr_orig=reserve_req
    try:
        reserve_req=rr_orig+eps
        pert=solve_case(1.0)
    finally:
        reserve_req=rr_orig

    approx=(pert['objective']-base_sol['objective'])/eps
    # If our mapping is wrong, reserve_mcp approx would be negative
    if abs(base_sol['reserve_mcp']-approx) > abs((-base_sol['reserve_mcp'])-approx):
        base_sol['reserve_mcp']*=-1
    base_sol['reserve_mcp']=float(max(0.0, base_sol['reserve_mcp']))
    return approx, base_sol['reserve_mcp']


# Solve base and validate price sign conventions
base_sol=solve_case(1.0)
checked_bus, approx_lmp, lmp_checked=validate_lmp_sign(base_sol)
approx_mcp, mcp_checked=validate_reserve_mcp_sign(base_sol)

# Counterfactual
cf_sol=solve_case(1.2)
# Apply same LMP sign convention to counterfactual (assuming same constraint form)
# Our solve_case uses lmp=-dual; if base sign was flipped, flip cf too.
if (lmp_checked - (-np.array(base_sol['lmp'])[checked_bus]))==0:  # shouldn't happen
    pass
# Compare base lmp computed post-check: we may have flipped base_sol['lmp'].
# Determine if flip occurred by checking against -dual again.
# easiest: recompute from dual sign stored? not stored; instead re-check quickly at same bus
# We'll infer flip by comparing base_sol lmp at checked bus to approx_lmp
flip = (abs(base_sol['lmp'][checked_bus]-approx_lmp) > abs((-base_sol['lmp'][checked_bus])-approx_lmp))
if flip:
    cf_sol['lmp']*=-1

# Impact analysis
cost_reduction=base_sol['objective']-cf_sol['objective']
delta=cf_sol['lmp']-base_sol['lmp']
order=np.lexsort((BUS_I, delta))  # primary delta, secondary bus id
# We want largest drop => most negative delta
order=order[np.argsort(delta[order])]
top3=[]
for idx in order[:3]:
    top3.append({
        'bus': int(BUS_I[idx]),
        'base_lmp': float(base_sol['lmp'][idx]),
        'cf_lmp': float(cf_sol['lmp'][idx]),
        'delta': float(delta[idx]),
    })

# congestion relieved = adjusted line not binding in CF (loading < 99%)
congestion_relieved = abs(cf_sol['target_flow']) < 0.99*cf_sol['target_limit']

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
    'reserve_mcp_dollars_per_MWh': float(base_sol['reserve_mcp']),
    'binding_lines': cf_sol['binding_lines'],
  },
  'impact_analysis': {
    'cost_reduction_dollars_per_hour': float(cost_reduction),
    'buses_with_largest_lmp_drop': top3,
    'congestion_relieved': bool(congestion_relieved)
  }
}

# Write and validate
out=Path('report.json')
out.write_text(json.dumps(report, indent=2, sort_keys=False))
# reload check
loaded=json.loads(out.read_text())
assert set(loaded.keys())=={'base_case','counterfactual','impact_analysis'}
assert isinstance(loaded['base_case']['lmp_by_bus'], list) and len(loaded['base_case']['lmp_by_bus'])==n_bus
assert isinstance(loaded['counterfactual']['lmp_by_bus'], list) and len(loaded['counterfactual']['lmp_by_bus'])==n_bus

print('Wrote report.json')
print('Base cost',base_sol['objective'],'CF cost',cf_sol['objective'],'reduction',cost_reduction)
print('Target line base flow/limit',base_sol['target_flow'],base_sol['target_limit'])
print('Target line cf flow/limit',cf_sol['target_flow'],cf_sol['target_limit'])
print('LMP sign check bus',int(BUS_I[checked_bus]),'approx',approx_lmp,'reported',lmp_checked)
print('Reserve MCP check approx',approx_mcp,'reported',mcp_checked)
