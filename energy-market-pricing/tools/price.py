"""Price the selected plan using the original three-period outage separator."""

from copy import copy
import numpy as np
from offers import plans, Horizon
from certificate import certify


def build_lp(data, chosen, pricing=True):
    j = Horizon(data)
    m = j.m
    fixed = 0.0
    lo = np.tile(m.pmin, (3, 1))
    hi = np.tile(m.pmax, (3, 1))
    offered = np.tile(m.reserve, (3, 1))
    for u in data["commitment"]["units"]:
        i = u["gen_row"] - 1
        s = chosen[i]
        _, cost, adder, maximum = next(item for item in plans(data, u) if item[0] == s)
        fast = pricing and u["fast_start"]
        if not fast:
            fixed += cost
        for t, flag in enumerate(s):
            if flag == "1":
                lo[t, i] = 0.0 if fast else u["online_min_mw"]
                hi[t, i] = maximum[t]
                if fast:
                    j.c[t * j.width + i] += j.d[t] * adder
            else:
                lo[t, i] = hi[t, i] = offered[t, i] = 0.0
            p = t * j.width + i
            j.bounds[p] = (lo[t, i], hi[t, i])
            j.bounds[p + j.ng] = (0.0, offered[t, i])
            if t and s[t - 1 : t + 1] != "11":
                j.up[t - 1, i] = j.down[t - 1, i] = m.pmax[i] + 1.0
    return j, fixed, lo, hi, offered


def certificate(lp, r, rates):
    j, _, lo, hi, offered = lp
    # Using the smaller production-only box for headroom gives a conservative
    # lower bound on reserve slack. Online P+R is capped by nameplate.
    proxy = copy(j)
    proxy.m = copy(j.m)
    proxy.m.pmin, proxy.m.pmax, proxy.m.reserve = lo, hi, offered
    return certify(proxy, r, rates)
