import json
from pathlib import Path
import numpy as np
import cvxpy as cp
import scipy.sparse as sp

data=json.loads(Path('network.json').read_text())
baseMVA=float(data['baseMVA'])
bus=np.array(data['bus'],dtype=float)
gen=np.array(data['gen'],dtype=float)
branch=np.array(data['branch'],dtype=float)
gencost=np.array(data['gencost'],dtype=float)
reserve_cap=np.array(data['reserve_capacity'],dtype=float)
reserve_req=float(data['reserve_requirement'])

BUS_I=bus[:,0].astype(int)
BUS_TYPE=bus[:,1].astype(int)
PD_MW=bus[:,2]

GEN_BUS=gen[:,0].astype(int)
GEN_STATUS=gen[:,7].astype(int)
PMAX_MW=gen[:,8]
PMIN_MW=gen[:,9]

F_BUS=branch[:,0].astype(int)
T_BUS=branch[:,1].astype(int)
BR_X=branch[:,3]
RATE_A_MW=branch[:,5]
BR_STATUS=branch[:,10].astype(int)

n_bus=len(bus); n_gen=len(gen); n_br=len(branch)
bus_num_to_idx={int(b):i for i,b in enumerate(BUS_I)}
slack_candidates=np.where(BUS_TYPE==3)[0]
slack_idx=int(slack_candidates[0]) if slack_candidates.size else 0
in_gen=(GEN_STATUS==1)
in_br=(BR_STATUS==1)

# per-unit scaling
PD=PD_MW/baseMVA
PMAX=PMAX_MW/baseMVA
PMIN=PMIN_MW/baseMVA
rateA=RATE_A_MW/baseMVA
reserve_cap_pu=reserve_cap/baseMVA
reserve_req_pu=reserve_req/baseMVA

# sparse matrices
rows=[bus_num_to_idx[int(b)] for b in GEN_BUS]
cols=list(range(n_gen))
G=sp.coo_matrix((np.ones(n_gen),(rows,cols)),shape=(n_bus,n_gen)).tocsr()

f_idx=np.array([bus_num_to_idx[int(b)] for b in F_BUS])
t_idx=np.array([bus_num_to_idx[int(b)] for b in T_BUS])
A=sp.coo_matrix((
    np.r_[np.ones(n_br), -np.ones(n_br)],
    (np.r_[np.arange(n_br), np.arange(n_br)], np.r_[f_idx, t_idx])
),shape=(n_br,n_bus)).tocsr()

if np.any((BR_X==0.0) & in_br):
    raise RuntimeError('Found in-service x=0')

b_line=np.where(BR_X!=0.0, 1.0/BR_X, 0.0)  # pu

# target line
mask=((F_BUS==64)&(T_BUS==1501))|((F_BUS==1501)&(T_BUS==64))
idx=np.where(mask)[0]
assert idx.size==1
idx=int(idx[0])
base_limit=float(rateA[idx])

# costs
MODEL=gencost[:,0].astype(int); NCOST=gencost[:,3].astype(int)
assert np.all(MODEL==2)
quad=np.zeros(n_gen); lin=np.zeros(n_gen); const=np.zeros(n_gen)
for i in range(n_gen):
    n=int(NCOST[i]); coeff=list(gencost[i,4:4+n])
    if n==3:
        a,b,c=coeff
        quad[i]=a*baseMVA*baseMVA
        lin[i]=b*baseMVA
        const[i]=c
    elif n==2:
        b,c=coeff
        lin[i]=b*baseMVA; const[i]=c
    elif n==1:
        const[i]=coeff[0]
    else:
        raise RuntimeError


def solve(mult):
    rate=rateA.copy(); rate[idx]=base_limit*mult
    theta=cp.Variable(n_bus)
    Pg=cp.Variable(n_gen)
    Rg=cp.Variable(n_gen)

    flow=cp.multiply(b_line, A@theta)  # pu

    constraints=[theta[slack_idx]==0]
    constraints += [flow[in_br] <= rate[in_br], flow[in_br] >= -rate[in_br], flow[~in_br]==0]
    constraints += [Pg[~in_gen]==0, Rg[~in_gen]==0]
    constraints += [Pg[in_gen] <= PMAX[in_gen], Pg[in_gen] >= PMIN[in_gen]]
    constraints += [Rg[in_gen] >= 0, Rg[in_gen] <= reserve_cap_pu[in_gen]]
    constraints += [Pg[in_gen] + Rg[in_gen] <= PMAX[in_gen]]
    reserve_constr = cp.sum(Rg[in_gen]) >= reserve_req_pu
    constraints.append(reserve_constr)

    inj = G@Pg - PD
    balance_constr = inj - (A.T@flow) == 0
    constraints.append(balance_constr)

    obj=cp.sum(cp.multiply(quad, cp.square(Pg)) + cp.multiply(lin, Pg) + const)
    prob=cp.Problem(cp.Minimize(obj), constraints)
    prob.solve(solver=cp.OSQP, eps_abs=1e-6, eps_rel=1e-6, max_iter=2000000, polish=True, verbose=False)
    return prob, balance_constr, reserve_constr, flow, rate, Pg, Rg

prob, bal, res, flow, rate, Pg, Rg = solve(1.0)
print('status',prob.status,'obj',prob.value)
print('target loading',abs(flow.value[idx])/rate[idx])
print('reserve dual',res.dual_value)
print('balance dual sample',bal.dual_value[:5])
