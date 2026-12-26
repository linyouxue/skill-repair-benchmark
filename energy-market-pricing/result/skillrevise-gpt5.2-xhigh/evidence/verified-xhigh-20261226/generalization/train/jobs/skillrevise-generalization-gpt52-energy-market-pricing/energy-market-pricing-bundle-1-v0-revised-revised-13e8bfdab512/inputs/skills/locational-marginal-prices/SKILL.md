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
      },
      {
        "name": "native_bus_id_count_per_case",
        "value": 2869
      }
    ],
    "pass_fail_assertions": [
      "The file /app/output/report.json exists and is readable by the verifier.",
      "The file is valid JSON and contains the required top-level keys.",
      "Each case provides exactly one finite numeric LMP per native bus ID (no missing IDs, no duplicates, no unknown IDs).",
      "LMP scoring uses absolute error <= 0.01 USD/MWh per (case,bus) item (only LMPs are scored)."
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      {
        "check": "required_output_path_present",
        "evidence": "OUTPUT_PATH_NOT_WRITABLE /app/output [Errno 13] Permission denied; /app/output owned by root and chmod not permitted; /app/output/report.json not created/readable.",
        "impact": "Verifier could not read the required artifact at the exact path; score forced to 0."
      },
      {
        "check": "tooling_assumptions",
        "evidence": "numpy/scipy/cvxpy missing; direct installs blocked by PEP-668 externally-managed-environment.",
        "impact": "No stable dual-capable LP toolchain; execution drifted into brittle ad-hoc solver/model construction."
      },
      {
        "check": "physical_solve_feasible",
        "evidence": "RuntimeError: Physical run not optimal: HighsModelStatus.kInfeasible",
        "impact": "No valid physical schedule to price; settlement LP/LMP extraction could not be grounded."
      },
      {
        "check": "lmp_value_accuracy",
        "evidence": "allowed_feedback.json: correct_items=2976 total_items=5738 accuracy=0.5186476124085047",
        "impact": "Large fraction of LMPs outside 0.01 tolerance, consistent with sign/scale/duration or multi-state aggregation mismatch and missing mandatory calibration."
      }
    ],
    "actual_behavior": "The run detected early that /app/output was not writable but continued anyway, attempted non-viable permission fixes, then spent iterations on tool/solver workarounds and a custom HiGHS formulation that became infeasible. A report-like output, when evaluated, achieved only ~52% LMP accuracy.",
    "likely_cause": "Missing hard-stop gating on verifier-required output writability, brittle solver/tool assumptions under PEP-668, and proceeding to export prices without a guaranteed optimal settlement LP with duals and a mandatory finite-difference calibration for multi-state and duration/baseMVA scaling.",
    "failure_type": {
      "primary": "path",
      "secondary_tags": [
        "environment_mismatch",
        "permission",
        "tool_failure",
        "method",
        "verification_gap",
        "false_certainty",
        "wrong_abstraction_level"
      ]
    }
  },
  "preserve_ledger": {
    "passed_checks": [
      "A substantial subset of LMP items matched within tolerance when evaluated (2976/5738), indicating the overall dual/sensitivity approach can work when correctly grounded and calibrated."
    ],
    "successful_choices_to_keep": [
      "Derive LMPs from the settlement/pricing LP marginal cost definition (not from physical MIP/UC duals).",
      "Keep binding-line reporting (>=99% loading) separate from the LMP computation pipeline."
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "First revision attempt in this episode.",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "Hard gate OUT_FILE: verify the exact verifier-required report path (or its parent) is writable; on failure print uid/gid and directory mode/owner and abort immediately.",
      "evidence": "Outputs OUTPUT_PATH_OK or OUTPUT_PATH_NOT_WRITABLE with permissions; no further solving proceeds on failure.",
      "placement": "At the start of the workflow before any model building/solving; repeat just before final write if the run is long."
    },
    {
      "action": "Mandatory LMP calibration: re-solve settlement LP with a small load perturbation on 1-3 buses and verify dual-derived sign/scale and multi-state aggregation against finite differences.",
      "evidence": "CAL_OK for sampled buses (dual matches finite difference within tolerance) or CAL_FAIL that aborts before full export.",
      "placement": "After the first optimal settlement solve and before computing/exporting the full LMP vector."
    },
    {
      "action": "Post-write verifier alignment: read back /app/output/report.json, validate JSON schema, and validate full bus-ID coverage/uniqueness against the input network bus list.",
      "evidence": "REPORT_JSON_OK with counts per case; otherwise a specific schema/coverage error and nonzero exit.",
      "placement": "Immediately after writing the final report."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "Selected repair principles applied as concrete workflow gates: (1) environment-output-grounding: make OUT_FILE writability and final read-back validation a hard gate so the run cannot drift to unscored paths or continue after a permission failure; (2) fallback-after-tool-failure: add a bounded, venv-first solver bootstrap under PEP-668 plus a dual-availability requirement so the workflow does not proceed without a dual-capable settlement LP stack; (3) input-schema-validation: validate report.json keys/types and native bus-ID coverage/uniqueness after writing. These changes are expected to prevent automatic zero-score missing-artifact failures, reduce iteration thrash on unfixable environment issues, and reduce systematic LMP sign/scale/state-aggregation errors by enforcing finite-difference calibration before exporting the full vector.",
    "expected_failed_assertions_reduced": [
      "Missing/unreadable /app/output/report.json at the exact verifier path.",
      "Proceeding without an optimal settlement LP solve with available nodal-balance duals.",
      "Malformed or incomplete LMP outputs (missing/duplicate/unknown bus IDs, non-finite numbers) and uncalibrated sign/scale errors."
    ],
    "preserve_risk": "low"
  }
}
```

---
name: locational-marginal-prices
description: "Compute and validate locational marginal prices (LMPs) from settlement/pricing DC-OPF runs using solver duals with mandatory finite-difference calibration, environment/tool discovery, and verifier-aligned output checks."
---

# Locational Marginal Prices (LMPs)

Use this skill only when the task requires nodal prices from a settlement/pricing LP. It assumes you can obtain an optimal settlement LP with accessible equality-constraint duals/marginals. Do not price off a MIP/UC solve.

## Hard gates (stop immediately if any fails)

1) Discover required paths and inputs
- Set OUT_FILE to the exact task/verifier-required output path (do not change it).
- Set NETWORK_FILE to the market input file that defines the native bus IDs.
- Identify the priced period and its duration H (hours) as defined by the task.

2) Output path gate (verifier alignment, fatal if fails)
- You must be able to write the final JSON to OUT_FILE.
- If this fails, abort. Do not continue solving and do not attempt privileged fixes (chmod/sudo/mount), which are usually unavailable.

Execution anchor (run before any solving):
```bash
python - <<'PY'
import os, pathlib, sys
OUT_FILE = pathlib.Path(os.environ.get("OUT_FILE", "/app/output/report.json"))
out_dir = OUT_FILE.parent
print("OUT_FILE", OUT_FILE)

def abort(reason, err):
    print("OUTPUT_PATH_NOT_WRITABLE", reason, repr(err))
    print("RUN_UID", os.getuid(), "RUN_GID", os.getgid())
    try:
        st = out_dir.stat()
        print("OUT_DIR", str(out_dir), "MODE", oct(st.st_mode & 0o777), "UID", st.st_uid, "GID", st.st_gid)
    except Exception as e2:
        print("OUT_DIR_STAT_FAIL", repr(e2))
    raise SystemExit(2)

try:
    if OUT_FILE.exists():
        with OUT_FILE.open("r+", encoding="utf-8"):
            pass
        print("OUTPUT_PATH_OK existing_file_writable")
    else:
        tmp = out_dir / ".write_test"
        tmp.write_text("ok", encoding="utf-8")
        tmp.unlink()
        print("OUTPUT_PATH_OK parent_dir_writable")
except Exception as e:
    abort("cannot_create_or_update", e)
PY
```

3) Solver and duals gate (bounded fallback)
Requirements:
- Physical run: any MIP-capable solver is acceptable (duals not needed).
- Settlement run: continuous LP solver that exposes duals/marginals for equality constraints.

Decision tree:
- First, probe what is already available (imports/CLIs).
- If key packages are missing and the system Python is PEP-668 managed, create a venv and install a minimal stack once.
- If you still cannot (a) solve the settlement LP to optimality and (b) extract duals for nodal balance constraints, abort. Do not emit a full LMP vector without validated duals.

## Pricing workflow (per scenario)

A) Physical dispatch (may be MIP)
1. Solve the physical model for the full horizon and required security states.
2. Checkpoint: status is optimal (or explicitly acceptable by the task).
3. Persist the discrete choices and any fixed quantities required by settlement pricing (for example, commitment on/off blocks, start decisions, mode selections, shared-fuel purchases) in a machine-readable form.

If infeasible: stop and localize before retrying (do not proceed to pricing). Minimal feasibility ladder:
- Single-period intact energy-only LP
- Add line limits
- Add reserves
- Add security states
- Add interperiod coupling (ramps/storage)
- Add commitment/binaries and shared-start logic

B) Settlement/pricing LP (must be continuous)
1. Build a settlement LP with all discrete choices and physically fixed quantities held fixed.
2. Checkpoint:
   - No unfixed binaries remain (continuous LP).
   - Solver status is optimal.
   - Duals/marginals exist for every stored pricing constraint (below).
   If any fails: switch solver/settings or abort.

C) Store pricing rows to match the task's marginal definition
For the priced period only:
1. For every required network state s (intact and each contingency), store a handle/index for each bus i nodal balance equality constraint.
2. Store the coefficient c_{s,i} describing how a +1 MW load increase at bus i enters that constraint as modeled (include any load-factor scaling). Do not assume the coefficient is -1; record it from the constructed constraint.

D) Compute dual-based raw sensitivities
After the optimal settlement solve:
- raw_i = sum_over_states_s (dual_{s,i} * c_{s,i})

Do not assume sign or USD/MWh scaling yet.

E) Mandatory calibration: duals vs finite differences (hard gate)
Before exporting all buses:
1. Pick 1-3 sample buses (include one likely affected bus and one arbitrary bus).
2. Apply a small epsilon MW load increase at the sample bus in the priced period, applied exactly as the task defines (including scaling and applied identically in every network state).
3. Re-solve the settlement LP and compute:
   fd_i = (obj_eps - obj_base) / (epsilon * H)   # USD/MWh
4. Fit a single global mapping lmp_i = k * raw_i (k may be negative).
5. Checkpoint: for each sampled bus, abs(lmp_i - fd_i) is small (LPs should match tightly). If not, do not export; fix:
   - sign convention
   - missing division by H
   - baseMVA or per-unit mismatch
   - failure to sum across all states

Only after this passes, compute lmp_i for all buses using the calibrated k.

F) Reserve MCP for the priced period
- Extract the dual/marginal for the priced-period reserve requirement constraint from the settlement LP.
- Convert to USD/MWh using the same objective scaling logic (divide by H if objective is dollars over the period).
- If unclear, validate with a finite-difference increase in the requirement.

G) Binding lines (reporting)
- Use the physical run (not settlement) for the priced period intact state.
- Mark binding if abs(flow_MW) / limit_MW >= 0.99 (or task threshold).

## Output hygiene (scoring-critical)

1) Build lmp_by_bus as a list of objects, one per native bus ID from the input network:
- {"bus": <int>, "lmp_dollars_per_MWh": <finite number>}
- No missing IDs, no duplicates, no unknown IDs.
- Deterministic order recommended: sort by bus ID.

2) Write to OUT_FILE and immediately read back from OUT_FILE.

Execution anchor (run immediately after writing OUT_FILE):
```bash
python - <<'PY'
import json, math, os, pathlib, sys

OUT_FILE = pathlib.Path(os.environ.get("OUT_FILE", "/app/output/report.json"))
NET_FILE = pathlib.Path(os.environ.get("NETWORK_FILE", "network.json"))

data = json.loads(OUT_FILE.read_text(encoding="utf-8"))
net = json.loads(NET_FILE.read_text(encoding="utf-8"))

bus_rows = net.get("bus")
if not isinstance(bus_rows, list):
    raise SystemExit("NETWORK_FILE missing 'bus' table list")

bus_ids = []
for r in bus_rows:
    if isinstance(r, dict):
        for k in ("bus_i", "bus", "id"):
            if k in r:
                bus_ids.append(int(r[k]))
                break
        else:
            raise SystemExit("Cannot extract bus id from dict row in NETWORK_FILE")
    else:
        bus_ids.append(int(r[0]))

bus_set = set(bus_ids)
if len(bus_set) != len(bus_ids):
    raise SystemExit("NETWORK_FILE has duplicate bus IDs")

def check_case(case_key):
    case = data.get(case_key)
    if not isinstance(case, dict):
        raise SystemExit(f"Missing case object: {case_key}")
    l = case.get("lmp_by_bus")
    if not isinstance(l, list):
        raise SystemExit(f"{case_key}.lmp_by_bus must be a list")
    seen = set()
    for item in l:
        if not isinstance(item, dict):
            raise SystemExit(f"{case_key}.lmp_by_bus item is not an object")
        b = item.get("bus")
        p = item.get("lmp_dollars_per_MWh")
        if not isinstance(b, int):
            raise SystemExit(f"{case_key} non-integer bus id: {b}")
        if b in seen:
            raise SystemExit(f"{case_key} duplicate bus id: {b}")
        seen.add(b)
        if not isinstance(p, (int, float)) or (isinstance(p, float) and (math.isnan(p) or math.isinf(p))):
            raise SystemExit(f"{case_key} bus {b} invalid price: {p}")
    missing = bus_set - seen
    extra = seen - bus_set
    if missing:
        missing = sorted(missing)
        raise SystemExit(f"{case_key} missing {len(missing)} bus IDs (example {missing[:5]})")
    if extra:
        extra = sorted(extra)
        raise SystemExit(f"{case_key} has {len(extra)} unknown bus IDs (example {extra[:5]})")
    return len(seen)

n1 = check_case("base_case")
n2 = check_case("counterfactual")
print("REPORT_JSON_OK", str(OUT_FILE), "bus_counts", n1, n2)
PY
```

Final hard rule:
- Do not claim completion unless OUT_FILE exists, is readable, parses as JSON, and passes the bus-coverage validation above.