---
name: locational-marginal-prices
description: Compute LMPs and reserve MCPs from a solved settlement (pricing) run,
  report near-binding lines, and assemble/validate the required base vs. counterfactual
  report.
---

## Steps
1. When constructing the **settlement** DC-OPF, keep explicit references to:
   - Each bus’s period-2 nodal balance constraints **for every network state** (intact + each single-line outage), since the load perturbation is applied identically in every state.
   - The period-2 reserve requirement constraint (for reserve MCP).
2. Solve the settlement optimization and extract LMPs from duals with correct aggregation and units:
   - If balance is written in **per-unit injections**, `(Pg_MW - Pd_MW)/baseMVA == B@theta`, then marginal $/MW = `dual * baseMVA`.
   - If balance is written in **MW**, `Pg_MW - Pd_MW == baseMVA*(B@theta)`, then marginal $/MW = `dual` (no extra `baseMVA` factor).
   - Sum the bus’s balance duals **across all network states** for period 2 (because the same load change appears in every state).
   - Convert $/MW to the required **USD/MWh** by dividing by the period-2 duration in hours.
3. Extract the reserve MCP from the reserve requirement dual:
   - Interpret the reserve dual as $/MW for the period; convert to **$/MWh (MW-hour)** by dividing by the period-2 duration.
   - Normalize signed zeros before writing.
4. Compute `binding_lines` using **second-period intact-state** physical flows and limits, including any line whose loading is `>= 99%` of its (scenario-adjusted) limit (store `from`, `to`, `flow_MW`, `limit_MW`).
5. Run counterfactual analysis by solving twice (base vs. modified line rating), then compute:
   - `cost_reduction_dollars_per_hour = base_cost - cf_cost`
   - top-3 `buses_with_largest_lmp_drop` ranked by `(base_lmp - cf_lmp)` (largest first), tie-break by ascending bus ID
   - `congestion_relieved` based on whether the adjusted line is **not** binding in the counterfactual.
6. Write `/app/output/report.json` with **exactly** the required top-level keys (`base_case`, `counterfactual`, `impact_analysis`) and verify it is freshly regenerated and complete:
   - Record the pre-run artifact timestamp/size (to detect stale output):  
     `stat -c '%y %s' /app/output/report.json 2>/dev/null || echo "report.json missing"`
   - Run the full base+counterfactual pipeline **to completion** (prefer foreground). If you must run it in the background, capture its PID and monitor until it exits, e.g.:  
     `ps -o pid,etime,pcpu,pmem,cmd -p <PID>`
   - Re-check `stat -c '%y %s' /app/output/report.json` after completion; only trust results if the file is newly created/updated.
   - Immediately reload JSON to validate before submission:
     - One LMP per native bus ID (no missing/duplicate IDs; expected count equals `len(bus)` from the case)
     - Both base and counterfactual solves reached the required termination (physical+settlement completed; no time-limit statuses)
     - No extra debug fields.

## Expected Result
Accurate per-bus period-2 LMPs and reserve MCPs from the settlement run, correct binding-line identification, and a schema-clean `/app/output/report.json` that passes structural checks (keys, counts, uniqueness) before scoring.
