"""Independent OPF cross-check using PYPOWER on the exact MATPOWER arrays."""
import json
import numpy as np
from pypower.api import runopf, ppoption

d = json.load(open("/root/network.json"))
ppc = {
    "version": "2",
    "baseMVA": float(d["baseMVA"]),
    "bus": np.array(d["bus"], dtype=float),
    "gen": np.array(d["gen"], dtype=float),
    "branch": np.array(d["branch"], dtype=float),
    "gencost": np.array(d["gencost"], dtype=float),
}

opt = ppoption(VERBOSE=0, OUT_ALL=0, PF_ALG=1, OPF_ALG=560, OPF_VIOLATION=1e-6)
r = runopf(ppc, opt)
print("success:", bool(r["success"]))
print("objective (pypower):", float(r["f"]))
print("sum Pg:", float(r["gen"][:, 1].sum()), "MW")
print("sum Qg:", float(r["gen"][:, 2].sum()), "MVAr")
