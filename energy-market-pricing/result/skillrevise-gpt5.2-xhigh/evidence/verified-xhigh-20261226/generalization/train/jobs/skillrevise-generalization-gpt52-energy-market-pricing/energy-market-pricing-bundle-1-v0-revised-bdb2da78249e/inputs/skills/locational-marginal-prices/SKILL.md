```REVISION_TRACE_JSON
{
  "verifier_contract": {
    "required_output_paths": [
      "/app/output/report.json"
    ],
    "required_schemas": [
      {
        "path": "/app/output/report.json",
        "format": "json",
        "top_level_keys": [
          "base_case",
          "counterfactual",
          "impact_analysis"
        ],
        "base_case_required_keys": [
          "total_cost_dollars_per_hour",
          "lmp_by_bus",
          "reserve_mcp_dollars_per_MWh",
          "binding_lines"
        ],
        "counterfactual_required_keys": [
          "total_cost_dollars_per_hour",
          "lmp_by_bus",
          "reserve_mcp_dollars_per_MWh",
          "binding_lines"
        ],
        "lmp_by_bus_item_schema": {
          "bus": "integer",
          "lmp_dollars_per_MWh": "number"
        },
        "impact_analysis_required_keys": [
          "cost_reduction_dollars_per_hour",
          "buses_with_largest_lmp_drop",
          "congestion_relieved"
        ]
      }
    ],
    "numeric_thresholds": [
      {
        "name": "lmp_abs_error_usd_per_mwh",
        "value": 0.01
      },
      {
        "name": "binding_line_loading_pct_threshold",
        "value": 99.0
      }
    ],
    "pass_fail_assertions": [
      "The file /app/output/report.json exists and is readable by the verifier.",
      "The file is valid JSON and contains the required top-level keys.",
      "Each case provides exactly one numeric LMP per native bus ID (no missing IDs, no duplicates).",
      "LMP scoring uses absolute error <= 0.01 USD/MWh per (case,bus) item (only LMPs are scored)."
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      {
        "check": "required_output_path_present",
        "evidence": "PermissionError: [Errno 13] Permission denied: '/app/output/report.json' and output written elsewhere.",
        "impact": "Verifier could not read the required artifact; candidate score 0.0."
      },
      {
        "check": "lmp_value_accuracy",
        "evidence": "allowed_feedback.json: correct_items=2976 total_items=5738 accuracy=0.5186476124085047",
        "impact": "Large fraction of LMPs outside 0.01 tolerance, consistent with sign/scale/state-aggregation mismatch."
      },
      {
        "check": "tooling_assumptions",
        "evidence": "Missing libraries (e.g., cvxpy/scipy/numpy) and PEP-668 externally-managed-environment blocked direct installs.",
        "impact": "Hard-coded CVXPY/solver workflow could not run; increased risk of ad-hoc, inconsistent dual/scaling handling."
      }
    ],
    "actual_behavior": "The workflow assumed a CVXPY+dual extraction path and did not preflight the verifier-required output path. The run encountered missing optimization tooling and a non-writable /app/output directory, preventing creation of /app/output/report.json. When a report-like output was available for feedback, many LMPs were incorrect.",
    "likely_cause": "Missing environment grounding (no early output-path writability check; no solver/dual availability discovery) plus wrong abstraction for this task family (prices must come from the settlement LP with multi-state perturbation semantics and duration-aware scaling; simplistic single-state dual scaling is brittle).",
    "failure_type": {
      "primary": "path",
      "secondary_tags": [
        "environment_mismatch",
        "permission",
        "verification_gap",
        "wrong_abstraction_level",
        "false_certainty"
      ]
    }
  },
  "preserve_ledger": {
    "passed_checks": [
      "When a report was evaluated, a substantial subset of LMP items (2976/5738) matched within tolerance, indicating parts of the modeling/dual approach can work when correctly grounded and scaled."
    ],
    "successful_choices_to_keep": [
      "Treat LMPs as marginal settlement cost (dual/sensitivity of nodal balance constraints) rather than ad-hoc heuristics.",
      "Use the task-defined binding-line threshold concept (near 99% of limit) for congestion reporting, but do not let it affect LMP extraction."
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "No prior revision trace in this episode.",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "Preflight: attempt to create and delete a small file in the task-required output directory, then later re-open the exact output file path after writing.",
      "evidence": "Printed sentinel like OUTPUT_PATH_OK and a final read-back parse OK from the exact required path (e.g., /app/output/report.json).",
      "placement": "At the start (before any heavy optimization) and at the end (immediately after writing the final report)."
    },
    {
      "action": "Calibration: finite-difference re-solve on 1-3 buses in the priced period to verify dual-derived sign and scaling (duration/baseMVA/state aggregation).",
      "evidence": "For sampled buses, dual-derived LMP matches finite-difference marginal cost within a small tolerance; otherwise sign/scale adjusted before full export.",
      "placement": "After the first successful settlement LP solve and before computing/exporting the full LMP vector."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "Selected repair principles and induced operations: (1) environment-output-grounding: adds an early writability test and a final existence/readability check at the exact task-required output path, preventing silent path drift that yields 0 score. (2) input-schema-validation: reloads and validates report.json (keys, types, bus-ID coverage/uniqueness) before completion, reducing unscorable/malformed outputs. (3) fallback-after-tool-failure: adds solver/tool discovery and one bounded fallback (use a solver stack that exposes duals; if blocked by PEP-668, use a venv) instead of hard-coding CVXPY/CLARABEL. These changes are expected to prevent the prior zero-score artifact-missing failure and to catch/repair common LMP sign/scale/state-aggregation mistakes earlier via finite-difference calibration.",
    "expected_failed_assertions_reduced": [
      "Missing /app/output/report.json (or writing outside the verifier-checked path).",
      "Malformed or incomplete JSON schema (non-list lmp_by_bus, missing keys, non-numeric prices).",
      "Silent wrong sign/scale for LMPs due to duration/baseMVA/multi-state aggregation mismatch (caught by finite-difference calibration)."
    ],
    "preserve_risk": "low"
  }
}
```

---
name: locational-marginal-prices
description: "Compute and validate locational marginal prices (LMPs) from settlement/pricing DC-OPF runs using solver duals (or verified finite differences). Designed for multi-period and security-constrained models; includes environment/tool discovery and strict output/schema checks."
---

# Locational Marginal Prices (LMPs)

LMPs are the marginal settlement cost of serving an additional MW of load at a bus in a specific pricing interval. In LP-based DC-OPF pricing runs, they can be obtained from duals/sensitivities, but only if you (a) extract them from the correct pricing problem, (b) match the task's perturbation definition (period, duration, and security states), and (c) validate sign/scaling.

## Preflight (before any heavy optimization)

1) Confirm inputs and discover the required output path
- Identify the task-required output file path (call it OUT_FILE). Do not change it and do not silently write elsewhere.
- Confirm required input files exist and are readable (e.g., the network snapshot JSON).

2) Confirm the output location is verifier-visible and writable
- Attempt a write+delete in OUT_FILE's parent directory. If this fails, stop and fix the environment (permissions, mount, sandbox rules). Producing results anywhere else will not be scored.

Execution anchor (run before solving):
```bash
python - <<'PY'
import pathlib, sys
OUT_FILE = pathlib.Path("/app/output/report.json")  # replace only if the task specifies a different path
test = OUT_FILE.parent / ".write_test"
try:
    test.write_text("ok", encoding="utf-8")
    test.unlink()
    print("OUTPUT_PATH_OK", str(OUT_FILE))
except Exception as e:
    raise SystemExit(f"OUTPUT_PATH_NOT_WRITABLE: {OUT_FILE.parent} :: {e}")
PY
```

3) Discover a solver stack that can return duals for the settlement LP
- Do not hard-code a modeling library or solver. Instead, probe what is available (imports and/or CLI tools).
- Requirement: for the settlement/pricing run (a continuous LP), you need access to equality-constraint marginals/duals (or an API that provides d(obj)/d(rhs)).
- Bounded fallback if key packages are missing:
  - If Python is "externally managed" (PEP 668) and you need packages, create and use a virtual environment, then install only the minimal stack you need.
  - If installs are not possible, you must switch to an already-available LP solver interface that exposes duals; otherwise you cannot reliably produce a full LMP vector for large networks.

## Use the correct optimization run for prices (do not price off the physical MIP)

- Do not use duals from a MIP/UC/commitment solve; MIP duals are undefined or solver-dependent and will misprice.
- Workflow rule:
  1. Physical run: solve for commitment/starts/modes and any other discrete decisions (may be MIP).
  2. Settlement/pricing run: fix all discrete decisions and any physically fixed quantities required by the market rules, then re-solve a continuous pricing problem (LP) for dispatch, flows, storage, and reserves at settlement offers.
  3. Extract LMPs and reserve MCP from the settlement LP only.

Checkpoint: explicitly assert the settlement model is continuous (no unfixed binaries) before trusting duals.

## Store the right constraints for the task's LMP definition (period + security states)

Many tasks define the LMP as: "marginal increase in optimized settlement cost for an infinitesimal extra MW consumed at bus i during period k, applied identically in every network state."

To match that definition:

1) While building the settlement LP, save handles (or row indices) for every nodal balance equality constraint that contains the priced load:
- Index them by (period k, network state s, bus i).
- Record the load coefficient in solver units for a +1 MW change at that bus and period, after all deterministic scalings (e.g., load_factors). Do not assume it is exactly -1; compute it from how you wrote the constraint.

2) After solving, aggregate across states exactly as the perturbation is applied:
- If the load increase applies in all states, the marginal cost must include all those constraints' dual contributions (not just the intact state).

## Dual-based LMP computation (with calibration)

1) Solve the settlement LP and validate dual availability
- Check solver status is optimal.
- Check every stored balance constraint has a dual/marginal populated.
- Hard rule: do not replace missing duals with 0.0. Missing duals means you cannot trust the LMP vector; change solver/settings or rebuild the LP.

2) Compute a raw marginal cost per bus from duals
- Use the general sensitivity rule: the derivative of optimal objective value w.r.t. a parameter equals the sum of (constraint marginal) times (how that parameter enters each constraint).
- Implement this by summing over all stored (state) constraints for the priced period at that bus.

Because solver sign conventions differ, treat the dual-to-price mapping as untrusted until calibrated (next section).

3) Convert to USD/MWh using the pricing period duration H (hours)
- If your settlement objective counts dollars over the period (typical when cost terms are multiplied by H), then:
  - USD/MWh = (dollars per MW over the period) / H
- If your objective is already per-hour for that period, then no division by H is needed.
Do not guess; confirm via finite differences.

## Required sign and scaling calibration (finite difference on a few buses)

Before exporting all buses, validate the dual-derived prices against the task's marginal definition.

Procedure (do this for 1-3 buses):
1) Choose epsilon in MW (e.g., 0.01 to 0.1 MW; large enough to exceed solver tolerances).
2) Modify the settlement model by increasing the priced-period load at the chosen bus by +epsilon MW, applied exactly as the task defines (including any load scaling, and identically in every network state if required).
3) Re-solve the settlement LP (all fixed physical decisions unchanged).
4) Compute:
   - fd_price_usd_per_mwh = (obj_eps - obj_base) / (epsilon * H)

Acceptance check:
- Dual-derived LMP for that bus must match fd_price_usd_per_mwh within a small tolerance (tight for an LP; loosen slightly if solver tolerances are coarse).
- If the sign is flipped, flip the dual mapping sign globally.
- If off by a constant factor, correct the scaling (most often period duration and/or any MW<->per-unit scaling embedded in the balance constraint).

Only proceed to compute and export the full LMP vector after this calibration passes.

## Reserve clearing price (MCP) for the priced period

If the task defines a reserve MCP as the marginal cost of tightening the reserve requirement in the priced period:

- Extract the marginal/dual of the reserve requirement constraint for that period from the settlement LP.
- Convert to USD/MWh using the same duration scaling logic used for energy (divide by H if the objective is dollars over the period).
- If dual conventions are unclear, validate with a finite-difference increase in the requirement on one period.

## Binding lines (only if required by the task report)

- Compute line loading in the task-specified state and period (often intact state in the priced period).
- Mark a line as binding if abs(flow_MW) / limit_MW >= 0.99 (or the task-specified threshold).
- Use the same flow sign convention consistently, but do not let binding-line logic change LMP extraction.

## Output hygiene and schema validation (scoring-critical)

Build lmp_by_bus as a list of objects:
- One entry per native bus ID in the input network.
- No duplicates, no missing IDs, no unknown IDs.
- "bus" must be an integer ID; "lmp_dollars_per_MWh" must be a finite JSON number (no NaN/Infinity).

Execution anchor (run immediately after writing OUT_FILE):
```bash
python - <<'PY'
import json, math, pathlib, sys

OUT_FILE = pathlib.Path("/app/output/report.json")  # replace only if the task specifies a different path
data = json.loads(OUT_FILE.read_text(encoding="utf-8"))

for case_key in ("base_case", "counterfactual"):
    case = data[case_key]
    l = case["lmp_by_bus"]
    if not isinstance(l, list):
        raise SystemExit(f"{case_key}.lmp_by_bus must be a list, got {type(l)}")
    seen = set()
    for item in l:
        b = item.get("bus")
        p = item.get("lmp_dollars_per_MWh")
        if not isinstance(b, int):
            raise SystemExit(f"{case_key} has non-integer bus: {b}")
        if not isinstance(p, (int, float)) or (isinstance(p, float) and (math.isnan(p) or math.isinf(p))):
            raise SystemExit(f"{case_key} bus {b} has invalid price: {p}")
        if b in seen:
            raise SystemExit(f"{case_key} has duplicate bus id: {b}")
        seen.add(b)

print("REPORT_JSON_OK", str(OUT_FILE), "counts:", {k: len(data[k]['lmp_by_bus']) for k in ('base_case','counterfactual')})
PY
```

Final hard rule (verifier alignment):
- The last step of the workflow must confirm OUT_FILE exists, is readable, and parses as valid JSON at the exact task-required path. If that fails, do not claim completion.