---
name: dc-power-flow
description: 'Build and use the DC power-flow (DC-OPF network) model: bus indexing,
  susceptance matrix, nodal balance, line flows, and thermal-limit checks.'
---

## Steps
1. Load `bus` and `branch` arrays and create a **bus-number → 0-index** mapping (bus IDs are not guaranteed contiguous).
   ```python
   bus_num_to_idx = {int(bus[0]): i for i, bus in enumerate(buses)}
   ```
2. Build the susceptance matrix **B** (and per-branch susceptances) using branch reactance `x = branch[k, 3]` (MATPOWER), with `b = 1/x` (skip `x==0`). For large networks, a sparse `B` is often faster; if you import `scipy.sparse as sp`, keep `sp` reserved for the module (don’t reuse it for scalars like `start_period`).
   ```python
   B = np.zeros((n_bus, n_bus))
   branch_b = []
   for br in branches:
       f = bus_num_to_idx[int(br[0])]
       t = bus_num_to_idx[int(br[1])]
       x = br[3]
       if x == 0:
           branch_b.append(0.0)
           continue
       b = 1.0 / x
       branch_b.append(b)
       B[f,f] += b; B[t,t] += b
       B[f,t] -= b; B[t,f] -= b
   ```
3. In any optimization with angles `theta`, fix exactly one slack/reference bus angle to zero (bus type `3` in MATPOWER):
   ```python
   slack_idx = next(i for i,b in enumerate(buses) if int(b[1]) == 3)
   constraints += [theta[slack_idx] == 0]
   ```
4. Enforce **nodal DC balance** using the same units consistently:
   - Per-unit form: `(Pg_MW - Pd_MW)/baseMVA == B @ theta`
   - MW form: `Pg_MW - Pd_MW == baseMVA * (B @ theta)`
5. Compute line flows in MW from solved angles and enforce thermal limits using `RATE_A = branch[k, 5]`:
   ```python
   flow_MW = (theta[f] - theta[t]) * (baseMVA / x)   # since b=1/x
   constraints += [flow_MW <= rateA, flow_MW >= -rateA]
   ```
6. For reporting congestion, compute `loading_pct = abs(flow_MW)/limit_MW*100` (limit from the scenario’s active ratings) and flag lines with `loading_pct >= 99.0` as binding/near-binding.

## Expected Result
A DC network model that (a) correctly handles non-contiguous bus IDs, (b) produces consistent flows/constraints, and (c) can identify near-binding lines from solved bus angles.
