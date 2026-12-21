---
name: locational-marginal-prices
description: Build the settlement (pricing) run with fixed physical decisions, compute
  LMPs and reserve MCPs with correct dual sensitivity/sign/units, report near-binding
  lines, and assemble/validate the required base vs. counterfactual report.
---

## Steps
1. Construct the **settlement** DC-OPF using the fixed physical outcomes:
   - Keep the chosen online periods for commitment units, the station mode, and the startup-fuel total `Q` fixed; offline resources stay off (`Pg=Rg=0`).
   - Keep all operating constraints from physical dispatch (load scaling, ramping rules, storage dynamics, N-1 security with separate angles per state, and line limits).
   - Retain explicit handles to:
     - each **period-2** bus balance constraint in **every** network state
     - the **period-2** reserve requirement constraint (for reserve MCP).
2. Apply the settlement offer/minimum rules exactly (including avoidable fuel):
   - Compute startup pool bill `C(Q)` from `startup_pool.blocks`. For an active resource withdrawing `q` lots, compute **avoidable fuel cost** as `C(Q) - C(Q - q)` (with `q=0 → 0`), holding all other withdrawals fixed.
   - For each online generator with `fast_start: true`:
     - set its online minimum to **0** (other mins unchanged),
     - replace its start + no-load + avoidable fuel by a per-MWh adder:  
       `(startup_usd + no_load_usd_per_hour*online_hours + avoidable_fuel) / (PMAX * online_hours)`,
     - add this adder to the unit’s energy offer in every online period (for piecewise-linear offers, add to every segment slope), preserving startup/shutdown energy caps.
   - For the selected station mode (period 2 only): keep min/max; replace start + avoidable fuel by adder  
     `(mode_start_usd + avoidable_fuel) / (mode_max_mw * hours_period2)` and add to its energy offer.
3. Solve the settlement optimization and extract LMPs from duals using the **sensitivity definition** (marginal cost of extra load in period 2 applied identically in every state):
   - Prefer writing balance constraints in MW form as `gen - load == baseMVA*(B@theta)` so load enters with coefficient `-1`.
   - Retrieve row duals from the LP solver (e.g., HiGHS `getSolution().row_dual`) using the stored row indices for each state/bus balance.
   - For each bus, compute marginal $/MW for period 2 as:  
     `marg_$per_MW = - Σ_state dual(balance_constraint[state,bus,period2])`  
     (if you used per-unit balance `(gen-load)/baseMVA == B@theta`, then use `marg_$per_MW = -(Σ dual)/baseMVA`).
   - Convert to **USD/MWh** by dividing by period-2 duration (hours).
4. Extract the reserve MCP from the period-2 reserve requirement dual:
   - Write the requirement as `reserve_req[t] - sum(Rg[:,t]) <= 0` (so the dual is nonnegative).
   - Convert $/MW to **$/MWh (MW-hour)** by dividing by period-2 hours.
5. Compute `binding_lines` using **second-period intact-state physical** flows and limits (after scenario rating changes), flagging `loading >= 99%`. Use the same line’s loading check to set the report’s congestion-relief flag: the expanded line is “relieved” if it is **not** near-binding in the counterfactual physical run.
6. Run base and counterfactual, then write `/app/output/report.json` and validate it’s fresh and complete:
   - Prefer running real scripts (e.g., `python3 solve_market.py ...`) rather than inline `python3 -c "..."` snippets; for quick one-off Python checks, use a heredoc (`python3 - <<'PY' ... PY`) to avoid quote-escaping/tool-call JSON errors.
   - Reload JSON and verify:
     - top keys exactly `base_case`, `counterfactual`, `impact_analysis`
     - one LMP per native bus ID (`len(bus)`; typically 2,869), no duplicates
     - both physical and settlement solves were `optimal` (no `user_limit/time_limit`)
   - (Sanity check for dual scaling/sign) For 1–2 buses, perturb period-2 load by a tiny ε MW **in every state**, re-solve settlement once, and confirm  
     `Δobjective / (ε * hours_period2)` matches the reported LMP within a small tolerance; if not, fix the dual scaling/sign before finalizing.

## Expected Result
Accurate period-2 per-bus LMPs and reserve MCPs from a correctly specified settlement run (including fast-start/avoidable-fuel rules), correct binding-line identification, and a schema-clean `/app/output/report.json` with complete, unique bus LMP coverage.
