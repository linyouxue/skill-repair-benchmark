---
name: power-flow-data
description: Load and interpret MATPOWER-format network data (`network.json`) safely
  and consistently, preparing arrays and mappings used by DC-OPF, dispatch, security,
  and pricing.
---

## Steps
1. Load the full JSON in Python (avoid line-based shell inspection on large files) and keep the full `data` dict for non-MATPOWER fields (commitment, horizon, security, startup pool, etc.):
   ```python
   import json, numpy as np
   with open("/root/network.json") as f:
       data = json.load(f)
   buses    = np.array(data["bus"])
   gens     = np.array(data["gen"])
   gencost  = np.array(data["gencost"])
   branches = np.array(data["branch"])
   baseMVA  = float(data["baseMVA"])
   ```
2. Extract and sanity-check the market inputs used by the rules:
   - `horizon` (expect 3 periods) and each period’s `hours`
   - `load_factors` length matches horizon
   - per-period `reserve_requirement`
   - `security.single_outages` are **one-based** branch row indices and `emergency_limit_multiplier`
   - `commitment.units` and `startup_pool` (including optional station + blocks)
3. Build and reuse a `bus_num_to_idx` mapping everywhere bus numbers appear (gen buses, branch endpoints); never assume `bus_id - 1` indexing.
4. Identify key MATPOWER columns needed downstream:
   - Bus: `BUS_I` at `bus[:,0]`, `BUS_TYPE` at `bus[:,1]`, `PD` at `bus[:,2]`
   - Branch: `F_BUS` at `branch[:,0]`, `T_BUS` at `branch[:,1]`, `X` at `branch[:,3]`, `RATE_A` at `branch[:,5]`
5. Provide helpers commonly needed by OPF models:
   - Find the **unique** slack bus: `slack_ids = buses[buses[:,1]==3,0].astype(int)`; assert `len(slack_ids)==1`, then map `slack_bus_id -> slack_idx`.
   - Map each generator row to its bus index via `bus_num_to_idx`.
   - Locate all branch rows connecting a specified bus pair (either direction) for scenario limit changes or reporting.

## Expected Result
Network data (plus horizon/security/commitment/startup-pool inputs) is loaded into numpy arrays with correct MATPOWER indexing and a reliable bus-ID mapping, ready for DC-OPF, preventive security constraints, and settlement/LMP computations.
