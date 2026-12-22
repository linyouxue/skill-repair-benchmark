---
name: locational-marginal-prices
description: Compute LMPs and reserve MCPs from a solved settlement (pricing) run,
  report near-binding lines, and assemble/validate the required base vs. counterfactual
  report.
---

## Steps
1. When constructing the **settlement** DC-OPF, keep explicit references to:
   - Each bus’s period-2 nodal balance constraint (for LMPs)
   - The period-2 reserve requirement constraint (for reserve MCP)
2. Solve the settlement optimization and extract prices from duals:
   - LMP at bus `i` = `dual(balance_i) * baseMVA` when the balance constraint is written in per-unit (`generation - load == B@theta`).
3. Extract the reserve MCP from the reserve requirement dual and normalize signed zeros before writing:
   ```python
   reserve_mcp = float(reserve_con.dual_value or 0.0)
   if reserve_mcp == -0.0: reserve_mcp = 0.0
   ```
4. Compute `binding_lines` using **second-period intact-state** flows and limits, including any line whose loading is `>= 99%` of its limit (store `from`, `to`, `flow_MW`, `limit_MW`).
5. Run counterfactual analysis by solving twice (base vs. modified line rating), then compute:
   - `cost_reduction_dollars_per_hour = base_cost - cf_cost`
   - top-3 `buses_with_largest_lmp_drop` ranked by `(base_lmp - cf_lmp)` (largest first), tie-break by ascending bus ID
   - `congestion_relieved` based on whether the adjusted line is **not** binding in the counterfactual.
6. Write `report.json` with **exactly** the required top-level keys (`base_case`, `counterfactual`, `impact_analysis`) and validate before submission:
   - One LMP per native bus ID (no missing/duplicate IDs)
   - Expected bus count (e.g., 2,869 for this dataset) and consistent types
   - No extra debug fields.

## Expected Result
Accurate per-bus period-2 LMPs and reserve MCPs from the settlement run, correct binding-line identification, and a schema-clean `report.json` that passes structural checks (keys, counts, uniqueness) before scoring.
