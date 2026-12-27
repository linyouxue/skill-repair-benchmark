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
        "case_required_keys": [
          "total_cost_dollars_per_hour",
          "lmp_by_bus",
          "reserve_mcp_dollars_per_MWh",
          "binding_lines"
        ],
        "lmp_by_bus_item_schema": {
          "bus": "integer",
          "lmp_dollars_per_MWh": "number (finite)"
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
      "The file is valid JSON and contains base_case, counterfactual, and impact_analysis.",
      "Each case provides exactly one finite numeric LMP per native bus ID (no missing IDs, no duplicates, no unknown IDs).",
      "LMP scoring uses absolute error <= 0.01 USD/MWh per (case,bus) item (only LMPs are scored)."
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      {
        "check": "required_output_path_present",
        "evidence": "OUTPUT_PATH_NOT_WRITABLE: PermissionError(13) when creating /app/output/report.json; /app/output owned by root with no write bit for agent user; report written elsewhere.",
        "impact": "Verifier could not read the required artifact at the exact path; score forced to 0."
      },
      {
        "check": "tooling_assumptions",
        "evidence": "Missing optimization/scientific packages (numpy/scipy/cvxpy) and direct installs blocked by PEP-668 externally-managed-environment.",
        "impact": "No stable dual-capable settlement LP stack; execution drifted into brittle solver/model workarounds."
      },
      {
        "check": "physical_solve_feasible",
        "evidence": "Physical run reported infeasible (HighsModelStatus.kInfeasible).",
        "impact": "No valid physical schedule to fix for settlement pricing; LMP pipeline not grounded."
      },
      {
        "check": "verifier_contract_alignment_for_lmps",
        "evidence": "allowed_feedback.json: correct_items=2976 total_items=5738 accuracy=0.5186 (many LMPs outside 0.01 tolerance).",
        "impact": "Systematic LMP definition mismatch likely (sign/scale, period-hours normalization, or multi-state aggregation); would fail even if path issue were fixed."
      }
    ],
    "actual_behavior": "After detecting the required output path was not writable, execution continued (including futile permission-change attempts) and produced an unscored report at a different path. In parallel, missing solver/tooling led to unstable modeling; the physical run became infeasible, and LMPs were exported without a guaranteed optimal settlement LP plus verified dual-to-USD/MWh calibration.",
    "likely_cause": "Missing fail-fast enforcement on verifier-required output path writability; incomplete/unstable solver bootstrap under PEP-668; proceeding past non-optimal/infeasible physical and settlement checkpoints; and insufficient contract-aligned calibration for the task's multi-state, priced-period marginal definition.",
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
      "A substantial subset of LMP items matched within tolerance (2976/5738), suggesting the overall settlement-dual sensitivity approach can work when correctly grounded and calibrated."
    ],
    "successful_choices_to_keep": [
      "Derive LMPs from the settlement/pricing LP marginal-cost definition (not from physical MIP/UC duals).",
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
      "action": "OUT_FILE hard gate: verify the exact task-required output file (or its parent directory) is writable; on failure print uid/gid and directory mode/owner and exit nonzero immediately.",
      "evidence": "Prints OUTPUT_PATH_OK <path> and continues, or OUTPUT_PATH_NOT_WRITABLE ... and exits.",
      "placement": "First step before any model building/solving; repeat immediately before final write."
    },
    {
      "action": "Dual-capable solver smoke test: solve a tiny LP and confirm equality-constraint duals are finite; if missing, bootstrap once via venv and re-test; abort if still failing.",
      "evidence": "Prints DUAL_SMOKE_OK <dual_value> before any full model work; otherwise exits nonzero.",
      "placement": "Immediately after output-path gate and before constructing the settlement LP."
    },
    {
      "action": "Post-write alignment: read back /app/output/report.json, validate JSON parse, required keys, and exact bus-ID coverage/uniqueness against the network bus list.",
      "evidence": "Prints REPORT_JSON_OK <path> bus_count <n> or REPORT_JSON_FAIL <reason> and exits nonzero.",
      "placement": "Immediately after writing the final report."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "Selected repair operators: (1) environment-output-grounding: make OUT_FILE writability and final read-back at the exact verifier path a non-bypassable gate, preventing unscored alternate-path outputs; (2) fallback-after-tool-failure: add a single bounded venv-first solver bootstrap plus a dual-smoke-test so the workflow cannot proceed without duals; (3) verifier-contract-alignment: require mandatory finite-difference calibration that matches the task's priced-period, multi-state load-perturbation definition and abort on mismatch. This directly addresses the observed missing-artifact failure, toolchain drift, and systematic LMP scaling/aggregation errors while preserving the settlement-LP pricing approach and separate binding-line reporting.",
    "expected_failed_assertions_reduced": [
      "Missing/unreadable /app/output/report.json at the exact verifier path.",
      "Proceeding without a dual-capable optimal settlement LP.",
      "Exporting LMPs without contract-aligned multi-state and period-duration calibration.",
      "Missing/duplicate/unknown bus IDs or non-finite LMP values in the report."
    ],
    "preserve_risk": "low"
  }
}
```

---
name: locational-marginal-prices
description: "Compute and validate locational marginal prices (LMPs) from a settlement/pricing DC-OPF LP using solver duals plus mandatory finite-difference calibration, with strict verifier-path and schema checks."
---

# Locational Marginal Prices (LMPs)

Use this skill only when the task requires nodal prices from a settlement/pricing LP (continuous). Do not compute LMPs from a physical MIP/UC solve.

## Hard gates (run in order; any failure is a hard stop)

### 1) Output path gate (verifier alignment, fatal)
- Set `OUT_FILE` to the exact task/verifier-required report path. Do not change it and do not write a fallback report anywhere else.
- If this gate fails: exit immediately. Forbidden after failure: chmod, chown, sudo/su, mount, or any attempt to "copy later".

Execution anchor (run first, before any solving):
```bash
python - <<'PY'
import os, pathlib, sys
OUT_FILE = pathlib.Path(os.environ.get("OUT_FILE", "/app/output/report.json"))
out_dir = OUT_FILE.parent

def fail(reason, err):
    print("OUTPUT_PATH_NOT_WRITABLE", reason, repr(err))
    print("UID", os.getuid(), "GID", os.getgid())
    try:
        st = out_dir.stat()
        print("OUT_DIR", str(out_dir), "MODE", oct(st.st_mode & 0o777), "OWNER_UID", st.st_uid, "OWNER_GID", st.st_gid)
    except Exception as e2:
        print("OUT_DIR_STAT_FAIL", repr(e2))
    raise SystemExit(2)

try:
    if OUT_FILE.exists():
        with OUT_FILE.open("r+", encoding="utf-8"):
            pass
    else:
        test = out_dir / ".write_test"
        test.write_text("ok", encoding="utf-8")
        test.unlink()
    print("OUTPUT_PATH_OK", str(OUT_FILE))
except Exception as e:
    fail("cannot_create_or_update_out_file_or_parent", e)
PY
```

### 2) Settlement solver + duals gate (bounded bootstrap)
Requirement: a solver path that can (a) solve an LP to optimality and (b) return equality-constraint duals for nodal balance constraints.

Decision:
- If the needed solver packages are not already importable, do not attempt system-wide installs in a PEP-668 environment. Create a local venv, install once, and re-test.
- If dual extraction still fails after one bootstrap attempt: abort (do not export approximate LMPs).

Example venv bootstrap (adjust only if your environment requires different activation):
```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -U pip
python -m pip install highspy
```

Execution anchor (run before building the full model; must print DUAL_SMOKE_OK):
```bash
python - <<'PY'
import math
from highspy import Highs

h = Highs()
inf = h.getInfinity()

x = h.addVar(0.0, inf)
h.changeColCost(x, 1.0)         # minimize x
h.addRow(1.0, 1.0, [x], [1.0])  # x == 1

h.run()
sol = h.getSolution()
dual = float(sol.row_dual[0])
ok = math.isfinite(dual)
print("DUAL_SMOKE_OK" if ok else "DUAL_SMOKE_FAIL", dual)
raise SystemExit(0 if ok else 2)
PY
```

## Pricing workflow (per scenario/case)

### A) Physical dispatch (may be MIP)
1. Solve the physical model for the full horizon and all required security states.
2. Checkpoint PHYS_OK: solver status is optimal and all discrete decisions and fixed quantities required by settlement are persisted (commitment on/off periods, station/mode selection, startup pool purchases, etc.).
3. If infeasible or non-optimal: stop. Do not proceed to settlement pricing. Localize with a minimal feasibility ladder (stop at first failing layer):
- single-period intact energy-only
- add transmission limits (intact)
- add reserves
- add security states (contingencies)
- add interperiod coupling (ramps, storage)
- add binaries and startup/shared-fuel logic

### B) Settlement/pricing LP (must be continuous)
1. Build the settlement LP with all physical discrete choices and startup quantities fixed.
2. Checkpoint SETTLE_OK:
- model is continuous (no unfixed binaries)
- solver status is optimal
- duals are available for every priced-period nodal balance equality in every required network state
If any condition fails: change solver/settings or abort; do not export LMPs.

### C) LMP extraction (priced period only) with mandatory calibration
1. For the priced period, for each network state `s` and bus `i`, store:
- the nodal balance equality constraint handle for that (s,i)
- the coefficient `c[s,i]` that your model applies to a +1 MW load increase at bus i (include any load-factor scaling and sign)
2. After the optimal settlement solve, compute raw sensitivities:
- `raw[i] = sum_s dual[s,i] * c[s,i]`
3. Mandatory finite-difference calibration (hard gate):
- Pick 1-3 sample buses.
- Apply a small epsilon MW load increase at the sampled bus in the priced period, applied identically in every network state (exactly matching the task's marginal definition).
- Re-solve settlement LP to optimality.
- Compute `fd[i] = (obj_eps - obj_base) / (epsilon * H)` in USD/MWh, where `H` is the priced-period duration in hours.
- Fit a single global mapping `LMP[i] = k * raw[i]` (k may be negative).
- Checkpoint CAL_OK: for each sampled bus, `abs(k*raw[i] - fd[i])` is small. If CAL_FAIL: abort and fix (common causes: wrong sign convention, missing division by H, incorrect baseMVA/per-unit scaling, averaging instead of summing across states).

Only after CAL_OK, compute `LMP[i]` for all buses using the calibrated `k`.

### D) Binding lines (reporting, separate from LMPs)
- Use the physical dispatch (not settlement) for the priced period intact state.
- Mark a line binding if `abs(flow_MW) / limit_MW >= threshold` (use the task threshold, commonly 0.99).

## Output hygiene (scoring-critical)

1. Derive the native bus ID list from `NETWORK_FILE` (do not guess IDs).
2. Build `lmp_by_bus` as a list of objects, one per native bus ID:
- `{"bus": <int>, "lmp_dollars_per_MWh": <finite number>}`
- no missing IDs, no duplicates, no unknown IDs
- deterministic order recommended: sort by bus ID
3. Write to `OUT_FILE` atomically (write a temp file in the same directory and rename).
4. Re-run the output path gate (Section 1) immediately before writing if the run was long.

Execution anchor (run immediately after writing OUT_FILE):
```bash
python - <<'PY'
import json, math, os, pathlib, sys
OUT_FILE = pathlib.Path(os.environ.get("OUT_FILE", "/app/output/report.json"))
NETWORK_FILE = pathlib.Path(os.environ.get("NETWORK_FILE", "network.json"))

def die(msg):
    print("REPORT_JSON_FAIL", msg)
    raise SystemExit(2)

try:
    report = json.loads(OUT_FILE.read_text(encoding="utf-8"))
except Exception as e:
    die(f"cannot_read_or_parse_out_file {e!r}")

for k in ("base_case", "counterfactual", "impact_analysis"):
    if k not in report:
        die(f"missing_top_level_key {k}")

try:
    net = json.loads(NETWORK_FILE.read_text(encoding="utf-8"))
except Exception as e:
    die(f"cannot_read_or_parse_network_file {e!r}")

bus_rows = net.get("bus")
if not isinstance(bus_rows, list):
    die("network missing 'bus' list")

def bus_id(row):
    if isinstance(row, dict):
        for k in ("bus_i", "bus", "id"):
            if k in row:
                return int(row[k])
        die("cannot_extract_bus_id_from_dict_row")
    return int(row[0])

bus_ids = [bus_id(r) for r in bus_rows]
if len(bus_ids) != len(set(bus_ids)):
    die("duplicate_bus_ids_in_network")
bus_set = set(bus_ids)

def check_case(case_key):
    case = report.get(case_key)
    if not isinstance(case, dict):
        die(f"missing_case_object {case_key}")
    l = case.get("lmp_by_bus")
    if not isinstance(l, list):
        die(f"{case_key}.lmp_by_bus_not_list")
    seen = set()
    for it in l:
        if not isinstance(it, dict):
            die(f"{case_key}.lmp_by_bus_item_not_object")
        b = it.get("bus")
        p = it.get("lmp_dollars_per_MWh")
        if not isinstance(b, int):
            die(f"{case_key}.bus_not_int {b!r}")
        if b in seen:
            die(f"{case_key}.duplicate_bus {b}")
        seen.add(b)
        if not isinstance(p, (int, float)) or not math.isfinite(float(p)):
            die(f"{case_key}.nonfinite_price bus {b} price {p!r}")
    if bus_set - seen:
        die(f"{case_key}.missing_bus_ids {len(bus_set - seen)}")
    if seen - bus_set:
        die(f"{case_key}.unknown_bus_ids {len(seen - bus_set)}")

check_case("base_case")
check_case("counterfactual")
print("REPORT_JSON_OK", str(OUT_FILE), "bus_count", len(bus_set))
PY
```

Final hard rule:
- Do not claim completion unless `/app/output/report.json` exists, is readable, parses as JSON, and passes the post-write validation above.