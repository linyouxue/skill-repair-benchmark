---
name: economic-dispatch
description: Formulate and solve the physical market-clearing (multi-period DC-OPF
  + reserves + commitment + storage + N-1 security), with correct cost accounting
  and solver/optimality requirements.
---

## Steps
1. Parse MATPOWER arrays and market inputs correctly:
   - `gen[:,0]` = GEN_BUS, `gen[:,8]` = PMAX, `gen[:,9]` = PMIN
   - Build `bus_num_to_idx` and map each generator to its bus index.
   - Read horizon data: `horizon[*].hours`, `load_factors`, per-period `reserve_requirement`, `security.single_outages`, and `emergency_limit_multiplier`.
   - For a scenario line-rating change, create a scenario-specific `branches` copy and scale `RATE_A` for **all** branch rows whose endpoints match the specified bus pair (either direction) before building network constraints.
   - If the repository/training run includes a reference solver (see `/execution-evidence/manifest.json`), start from that structure instead of reverse-engineering solver APIs interactively.
2. Build **linear energy offer** cost from `gencost` (as specified: “linear energy offers”):
   - If piecewise linear (MODEL=1), convert `(P,C)` breakpoints to incremental segment slopes and model energy with segment variables so the objective stays linear.
   - If polynomial (MODEL=2), use the **linear** coefficient on `P` (the $/MWh term) as the offer price; ignore constant/higher-order terms for energy offers.
   - Apply production cost in dollars as `hours[t] * offer_price_or_segment_cost * Pg[i,t]` (or segment-MW) per period.
3. Add reserve co-optimization (per period):
   - Decision vars: `Pg[i,t]` (MW) and `Rg[i,t]` (MW).
   - Constraints: `Rg >= 0`, `Rg <= reserve_capacity[i]`, and **capacity coupling** `Pg + Rg <= PMAX`.
   - Meet `reserve_requirement[t]` separately in each period. Reserve has **no direct cost**.
4. Add the shared multi-period operating constraints:
   - **Load scaling**: `Pd_bus,t = PD_bus * load_factors[t]` (no load shedding).
   - **Ramping between period midpoints**: for adjacent periods `t,t+1`, use  
     `Δh = hours[t]/2 + hours[t+1]/2`, then  
     `-ramp_down[i]*Δh <= Pg[i,t+1]-Pg[i,t] <= ramp_up[i]*Δh`.  
     For units in `commitment.units`, apply these ramp constraints **only when online in both adjacent periods**.
   - **Storage** (no reserve): charge/discharge each in `[0, power_mw]`; update stock  
     `E[t+1]=E[t] + hours[t]*(charge*η_c - discharge/η_d)`; enforce initial/final stock and `[0, energy_mwh]`. Pay `throughput_fee_per_mwh` on both charge and discharge MWh.
   - **Preventive security**: for every period, the same `Pg/Rg/storage` must satisfy the intact network and each single-line outage (use `dc-power-flow` constraints; separate angles per state; outage limits use `emergency_limit_multiplier` after any scenario expansion). Count costs **once per period** (not per state).
5. Physical commitment + peaking station + startup fuel must match the spec, and the solve must be optimal:
   - For the 12 units in `commitment.units` (one-based `gen_row`):
     - Start offline; choose “off” or one contiguous on-block of whole periods meeting `minimum_run_hours`.
     - Enforce `max_starts_per_period` (no starts before period 1).
     - When online: replace PMIN with `online_min_mw`; enforce `startup_max_mw` in the first online period and `shutdown_max_mw` in the last online period (energy only); reserve coupling still uses nameplate PMAX.
     - Add no-load charges (`no_load_usd_per_hour * online_hours`) and startup charges based on elapsed offline hours and `startup_usd` tiers.
   - Model the additional `startup_pool.station` (period 2 only): off or pick exactly one mode, consumes a start slot in period 2, output in `[min_mw, max_mw]` (and 0 otherwise), identical across network states; cost = start + energy cost.
   - Startup fuel pool: compute each started resource’s lots, total `Q`, and add the block cost `C(Q)` (fill cheapest blocks first; limited total lots).
   - **MIP efficiency**: if using commitment binaries, prefer per-unit **pattern selection** (off or contiguous block) and derive on/start indicators from pattern choice; use pattern-derived start counters for start-slot limits.
   - **Optimality is mandatory**: solve with a MIP-capable solver (e.g., HiGHS) with `mip_rel_gap` ≈ 0 and sufficient `time_limit` to reach `optimal`. If status is `user_limit/time_limit` (or a nonzero MIP gap), treat the physical run as **not done** and rerun with a tighter/stronger formulation or higher limit; do **not** proceed to settlement/LMPs.
   - If using `highspy`, rely on the known high-level methods (avoid ad-hoc introspection): create variables with `addVariable/addVariables`, set sense with `changeObjectiveSense(1)` (ObjSense “min” is `1`), and (if reusing a built model for the counterfactual) update affected line-limit row bounds with `changeRowBounds` / `changeRowsBounds`.
   - When changing solver settings, update all call sites (base + counterfactual), and verify syntax with:
     - `python3 -m py_compile solve_market.py`
6. After solving, keep full-precision results and record the fixed physical decisions needed for settlement:
   - unit on/off by period, station mode, each resource’s startup-lot withdrawal, total `Q`, and total physical dollars (then compute average $/hour as `total_dollars / sum(hours)`).

## Expected Result
A physically feasible, N-1-secure, **optimal** multi-period dispatch/commitment whose fixed decisions (commitment, station, startup fuel) can be passed into the settlement/pricing run without introducing LMP errors from non-optimal or mismatched physical schedules.
