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

BUS_I=bus[:,0].astype(int); BUS_TYPE=bus[:,1].astype(int)
PD=bus[:,2]/baseMVA
GEN_BUS=gen[:,0].astype(int); GEN_STATUS=gen[:,7].astype(int)
PMAX=gen[:,8]/baseMVA; PMIN=gen[:,9]/baseMVA
F_BUS=branch[:,0].astype(int); T_BUS=branch[:,1].astype(int)
BR_X=branch[:,3]; RATE_A=branch[:,5]/baseMVA; BR_STATUS=branch[:,10].astype(int)

n_bus=len(bus); n_gen=len(gen); n_br=len(branch)
bus_num_to_idx={int(b):i for i,b in enumerate(BUS_I)}
slack_idx=int(np.where(BUS_TYPE==3)[0][0])
in_gen=(GEN_STATUS==1); in_br=(BR_STATUS==1)

rows=[bus_num_to_idx[int(b)] for b in GEN_BUS]
cols=list(range(n_gen))
G=sp.coo_matrix((np.ones(n_gen),(rows,cols)),shape=(n_bus,n_gen)).tocsr()

f_idx=np.array([bus_num_to_idx[int(b)] for b in F_BUS]); t_idx=np.array([bus_num_to_idx[int(b)] for b in T_BUS])
A=sp.coo_matrix((np.r_[np.ones(n_br),-np.ones(n_br)], (np.r_[np.arange(n_br),np.arange(n_br)], np.r_[f_idx,t_idx])), shape=(n_br,n_bus)).tocsr()

b_line=1.0/BR_X

mask=((F_BUS==64)&(T_BUS==1501))|((F_BUS==1501)&(T_BUS==64))
target=int(np.where(mask)[0][0])

# costs scaled
quad=np.zeros(n_gen); lin=np.zeros(n_gen); const=np.zeros(n_gen)
for i,row in enumerate(gencost):
    n=int(row[3]); coeff=list(row[4:4+n])
    if n==3:
        a,b,c=coeff
        quad[i]=a*baseMVA*baseMVA
        lin[i]=b*baseMVA
        const[i]=c
    elif n==2:
        b,c=coeff
        lin[i]=b*baseMVA
        const[i]=c
    else:
        const[i]=coeff[0]

reserve_cap_pu=reserve_cap/baseMVA
reserve_req_pu=reserve_req/baseMVA

def solve(mult):
    rate=RATE_A.copy(); rate[target]*=mult
    theta=cp.Variable(n_bus)
    Pg=cp.Variable(n_gen)
    Rg=cp.Variable(n_gen)
    flow=cp.multiply(b_line, A@theta)

    constraints=[theta[slack_idx]==0]
    constraints += [flow[in_br] <= rate[in_br], flow[in_br] >= -rate[in_br], flow[~in_br]==0]
    constraints += [Pg[~in_gen]==0, Rg[~in_gen]==0]
    constraints += [Pg[in_gen] <= PMAX[in_gen], Pg[in_gen] >= PMIN[in_gen]]
    constraints += [Rg[in_gen] >= 0, Rg[in_gen] <= reserve_cap_pu[in_gen]]
    constraints += [Pg[in_gen] + Rg[in_gen] <= PMAX[in_gen]]
    res_constr=cp.sum(Rg[in_gen]) >= reserve_req_pu
    constraints.append(res_constr)
    inj=G@Pg - PD
    bal_constr=inj - A.T@flow == 0
    constraints.append(bal_constr)

    obj=cp.sum(cp.multiply(quad, cp.square(Pg)) + cp.multiply(lin, Pg) + const)
    prob=cp.Problem(cp.Minimize(obj), constraints)
    prob.solve(solver=cp.HIGHS, verbose=False)
    return prob, bal_constr, res_constr, flow, rate

prob, bal, res, flow, rate = solve(1.0)
print('status',prob.status,'obj',prob.value)
print('dual balance finite?',np.isfinite(bal.dual_value).all())
print('dual res',res.dual_value)
print('target loading',abs(flow.value[target])/rate[target])
