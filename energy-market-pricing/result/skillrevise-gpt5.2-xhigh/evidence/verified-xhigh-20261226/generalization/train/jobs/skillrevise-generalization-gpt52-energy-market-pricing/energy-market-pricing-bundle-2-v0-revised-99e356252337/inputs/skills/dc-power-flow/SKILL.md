```json
{
  "verifier_contract": {
    "required_output_paths": [
      "/app/output/report.json"
    ],
    "required_schemas": [
      "report.json must be valid JSON with top-level keys: base_case, counterfactual, impact_analysis. base_case.lmp_by_bus and counterfactual.lmp_by_bus must be arrays of objects {bus:int, lmp_dollars_per_MWh:number} covering every native bus ID exactly once (2,869 in this task)."
    ],
    "numeric_thresholds": [
      "LMP scoring tolerance: absolute error <= 0.01 USD/MWh per bus, per case.",
      "binding_lines threshold: loading >= 0.99 of limit (period 2, intact state)."
    ],
    "pass_fail_assertions": [
      "The file /app/output/report.json exists and is readable by the verifier.",
      "Each case contains exactly one LMP per native bus ID (no missing IDs, no duplicates, numeric values)."
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      "Could not write the required output artifact to /app/output/report.json (PermissionError).",
      "When a report was scored, only ~52% of LMPs matched within 0.01 USD/MWh."
    ],
    "actual_behavior": "Attempted to write /app/output/report.json and later copy into /app/output; both failed with permission denied. A report was written to a non-verifier path (/root/report.json). The verifier score was 0.0; separate feedback indicates widespread LMP mismatches even when a report is parsed.",
    "likely_cause": "Primary: output-path permission mismatch (/app/output owned by root and not writable by the agent user), so the verifier-visible artifact was missing. Secondary: the prior skill operated at a DC power-flow subroutine level and did not enforce a spec-faithful SCOPF/settlement pricing workflow or validate the dual-to-LMP mapping (state aggregation/sign/duration), leading to many incorrect prices. Repair operators applied in the revision: (1) environment-output-grounding via an early write-probe and a final existence/readability check at the exact required path; (2) input-schema-validation via reload-and-assert checks for keys, types, and full bus coverage; (3) fallback-after-tool-failure via bounded solver/dependency discovery with a venv fallback and a stop condition if dual-capable solvers are unavailable.",
    "failure_type": {
      "primary": "path",
      "secondary_tags": [
        "environment_mismatch",
        "permission",
        "verification_gap",
        "method"
      ]
    }
  },
  "preserve_ledger": {
    "passed_checks": [
      "Diagnosed output directory ownership/permissions using uid/gid and directory listing instead of assuming writability."
    ],
    "successful_choices_to_keep": [
      "Use explicit bus ID -> index mapping; never assume bus IDs are contiguous or equal to array indices."
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "Preflight: attempt a write-probe to the task-required output path (or a same-directory temp file) and read it back; abort early on PermissionError.",
      "evidence": "Probe succeeds (no PermissionError) and the target path is readable, or a clear permission/mount diagnostic is produced before any heavy computation.",
      "placement": "At the start of the workflow, before installing deps or building/solving optimization models."
    },
    {
      "action": "Pricing sanity check: finite-difference perturbation of period-2 load at a few buses across all security states, compare objective delta to extracted dual-based LMPs.",
      "evidence": "Finite-difference prices match dual-based LMPs within a small tolerance; otherwise the LMP sign/state aggregation/duration scaling is corrected before generating all buses.",
      "placement": "After the settlement LP solve and before generating the full lmp_by_bus outputs."
    },
    {
      "action": "Post-write validation: reload /app/output/report.json and validate required keys plus exact bus coverage/uniqueness for both cases.",
      "evidence": "JSON parses; lmp_by_bus is a list with length equal to the number of buses; bus IDs are unique integers; the file is readable at the verifier path.",
      "placement": "Immediately after writing the final report."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "High: prevents zero-score runs caused by missing/unreadable verifier artifacts by enforcing output-path writability up front and at finish; reduces false certainty via schema and bus-coverage checks; improves LMP correctness odds by specifying settlement dual aggregation and requiring finite-difference spot checks to catch sign/unit/state-aggregation errors.",
    "expected_failed_assertions_reduced": [
      "Missing/unreadable /app/output/report.json",
      "Malformed report schema (wrong types/keys, non-list lmp_by_bus)",
      "Duplicate or missing bus IDs in lmp_by_bus",
      "Systematic LMP sign/unit/state-aggregation errors not detected before submission"
    ],
    "preserve_risk": "low"
  }
}
```

---
name: dc-opf-market-pricing
description: "Security-constrained multi-period DC-OPF market clearing plus settlement repricing. Use when you must compute LMPs/reserve MCPs (dual-based) and write a verifier-checked report.json; includes environment, solver, and output-path guardrails."
---

# DC-OPF Market Clearing and Pricing (with N-1 security)

This skill is for tasks that require running market clearing (often with commitment/start logic) and then computing settlement prices (LMPs) from a repricing run. Do NOT use this skill for simple DC power-flow-only calculations.

## Preflight (fail fast)

1. Identify the task-specified input file path (e.g., a MATPOWER-style network.json) and the task-specified output file path (e.g., /app/output/report.json). Do not assume defaults if the task provides explicit paths.
2. Verify the input file exists and is readable (parseable JSON).
3. Verify the exact required output path is writable before any heavy computation.

Execution anchor (placement: start):
- Action: perform a write-probe to the required output path, then read it back.
- Expected evidence: the probe succeeds without PermissionError and the path is readable afterwards.

Rules if the probe fails:
- Inspect whether the parent directory is writable and whether the exact output file already exists and is writable.
- If the required path cannot be written, stop immediately. Do not proceed and do not write to an alternate location, because the verifier will not score it.

4. Tooling discovery (bounded fallback):
- You need (a) a MILP-capable solver for the physical dispatch if commitment/station starts are present, and (b) an LP solver that exposes duals for settlement pricing.
- If the required Python numeric/solver libraries are missing, use one bounded recovery:
  - Create an isolated virtual environment and install only the minimum solver stack allowed in the environment, then re-check imports/solver availability.
- If you cannot obtain a dual-capable LP solver and an MILP solver, stop and surface the blocker. Do not emit heuristic or incomplete LMPs.

## Network indexing (avoid off-by-one)

Bus and generator identifiers are often non-contiguous. Always map native IDs to 0-based indices for arrays, but keep native IDs for reporting.

```python
bus_ids = [int(row[0]) for row in buses]
bus_id_to_idx = {bid: i for i, bid in enumerate(bus_ids)}
```

Validate:
- Every branch endpoint bus ID appears in the bus table.
- A reference/slack bus exists; if multiple exist, pick deterministically and log the choice.

## Two-scenario workflow (base vs counterfactual)

For each scenario:
1. Start from the same parsed input data.
2. Apply only the scenario change (e.g., expand the thermal rating of a specific line).
3. Verify the change was applied by printing/counting the affected branch rows and their limits.

Ambiguity rule:
- If multiple branch rows connect the same (from,to) pair (parallel circuits), do not guess silently. Either update all matching rows consistently or require an explicit decision; record which rows were changed.

## Security-constrained DC model structure (shared by both runs)

Build the model over:
- Periods t in the horizon (with duration in hours and per-period load_factors scaling demand), and
- Network states s: intact plus each listed single-line outage.

Discovery rule:
- Construct the set of states directly from input. For each outage, remove only the specified one-based branch row in that state; keep parallel circuits.

DC flow definition per (state, period):
- For each in-service branch (i,j,x), flow_ij = baseMVA * (theta_i - theta_j) / x
- Use a separate theta vector per (state, period); fix the reference bus angle in every state/period.

## Physical dispatch run (minimize total dollars)

Goal: choose discrete commitment/station starts (if any) and continuous dispatch that is feasible in every state, minimizing total dollars over the horizon. Count costs once per period (not per state) and multiply variable costs by period duration where specified.

Implement these constraints (common sources of incorrect prices if missed):
- Power balance at every bus, in every (state, period), with demand scaled by load_factors.
- Thermal limits:
  - Intact: abs(flow) <= RATE_A (after any scenario expansion)
  - Outages: abs(flow) <= emergency_limit_multiplier * intact_limit (apply multiplier after expansion)
- Generator energy bounds (respect negative PMIN if present) and reserve coupling: Pg + R <= PMAX; R <= reserve_capacity.
- Reserve requirement each period: sum R >= requirement; storage provides no reserve.
- Interperiod ramping:
  - Compute hours_between_midpoints from period durations.
  - Apply ramp constraints between adjacent periods for always-available units.
  - For commitment units, apply ramp constraints only between adjacent periods where the unit is online in both (otherwise rely on startup/shutdown caps and on/off logic).
- Commitment logic if present: contiguous online block, minimum run hours, max starts per period, online minimum, startup/shutdown max caps, no-load and startup charges.
- Startup fuel pool: model the convex block-filling cost with bounded continuous variables; do not redistribute costs proportionally later.

Checkpoint:
- The physical run must be proven optimal (not "feasible", not "time limit") before using its discrete decisions and fuel purchases as fixed inputs to settlement.

## Settlement/pricing run (continuous re-optimization with fixed discrete choices)

Freeze from the physical run:
- Commitment unit on/off schedule and starts,
- Station mode selection (or off),
- Startup fuel withdrawals and total Q (so avoidable fuel costs are well-defined).

Then re-optimize only continuous decisions (Pg, R, storage, angles) under the settlement offer rules:
- For fast-start units: lower minimum to 0 and convert start + no-load + avoidable fuel into an energy-offer adder as specified; keep startup/shutdown caps.
- For the station: keep min/max; convert start + avoidable fuel into an energy-offer adder; if off, exclude it.

Use an LP solver that provides duals for equality constraints.

## LMP and reserve MCP extraction (period 2)

LMP definition: marginal increase in optimized settlement cost for an infinitesimal extra MW of load at that bus, applied uniformly during period 2 and identically in every network state.

Procedure:
1. For each bus b, collect the dual value of the period-2 power balance equality at b for every network state s.
2. Aggregate across states exactly as the load perturbation is applied:
   - marginal_cost_per_MW = sum_s dual_balance[b,s,period2]  (verify sign)
3. Convert to USD/MWh by dividing by the period-2 duration in hours.

Execution anchor (placement: after settlement solve, before full report):
- Action: pick 3-5 buses and perturb period-2 load by a small epsilon MW at those buses in every state; re-solve the settlement LP.
- Expected evidence: (obj_eps - obj_base) / (epsilon * duration_hours) matches the extracted LMP within a small tolerance. If not, fix sign/state aggregation/duration scaling before computing all buses.

Reserve MCP (period 2):
- Use the dual of the period-2 reserve requirement constraint, then divide by period-2 duration to report USD/MWh of reserve.

## Report assembly and verifier-aligned output handling

Assemble a report object with:
- base_case and counterfactual:
  - total_cost_dollars_per_hour = physical_total_cost_usd / total_horizon_hours
  - lmp_by_bus: list of {bus, lmp_dollars_per_MWh} for every native bus ID exactly once
  - reserve_mcp_dollars_per_MWh from settlement
  - binding_lines from the physical run, period 2, intact state only, where abs(flow)/limit >= 0.99
- impact_analysis:
  - cost_reduction_dollars_per_hour
  - buses_with_largest_lmp_drop: top 3 by (base_lmp - cf_lmp), tie-break by ascending bus ID
  - congestion_relieved: true iff the adjusted line is NOT binding in the counterfactual (per the task definition)

Hard output rules:
1. Write JSON to the exact required output path. Do not redirect output to a different directory.
2. Immediately reload the file and validate schema and coverage.

Execution anchor (placement: final step):
- Action: reload the written file from the required path and validate:
  - file exists and is readable
  - JSON parses
  - required keys exist
  - lmp_by_bus is a list and has exactly one entry per native bus ID (unique integer bus IDs, finite numeric prices)
- Expected evidence: validation passes. If any check fails, stop and report the failure; do not claim completion.