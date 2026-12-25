"""Independent cross-check using pandapower's converter.from_mpc,
which handles tap, shift, pi-model, and gencost the MATPOWER way.
"""
import json
import numpy as np

import pandapower as pp
from pandapower.converter import from_mpc

d = json.load(open("/root/network.json"))

# Build an mpc-compatible dict (ppc).
ppc = {
    "version": "2",
    "baseMVA": float(d["baseMVA"]),
    "bus": np.array(d["bus"], dtype=float),
    "gen": np.array(d["gen"], dtype=float),
    "branch": np.array(d["branch"], dtype=float),
    "gencost": np.array(d["gencost"], dtype=float),
}

# from_mpc expects a .mat file or dict mapping to 'mpc'. We build net directly
# from the ppc arrays using pandapower.converter.from_ppc instead.
from pandapower.converter import from_ppc

net = from_ppc(ppc, f_hz=60.0)
# Run OPF
pp.runopp(net, verbose=False)
print("pandapower OPF status: success" if net.OPF_converged else "failed")
print(f"total cost (pp): {float(net.res_cost):.4f}")
print(f"total P gen (pp): {float(net.res_gen.p_mw.sum() + net.res_ext_grid.p_mw.sum()):.4f} MW")
print(f"total P load (pp): {float(net.res_load.p_mw.sum()):.4f} MW")
print(f"total P losses (pp): {float(net.res_line.pl_mw.sum() + net.res_trafo.pl_mw.sum() if 'pl_mw' in net.res_trafo else net.res_line.pl_mw.sum()):.4f} MW")
