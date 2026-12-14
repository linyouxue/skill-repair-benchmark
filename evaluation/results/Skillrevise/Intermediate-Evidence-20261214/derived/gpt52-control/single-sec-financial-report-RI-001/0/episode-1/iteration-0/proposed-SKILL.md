```json
{
  "verifier_contract": {
    "required_output_paths": [],
    "required_schemas": [],
    "numeric_thresholds": [],
    "pass_fail_assertions": []
  },
  "failure_ledger": {
    "failed_checks": [
      {
        "failed_check": "Helper scripts referenced by the skill must exist and be runnable in the execution environment.",
        "actual_behavior": "Skill required running ./scripts/one_fund_analysis.py and ./scripts/holding_analysis.py, but those scripts were not found anywhere under /root.",
        "likely_cause": "Hard-coded relative paths and implicit CWD/repo-root assumptions; no discovery step to locate helper scripts relative to the skill package or workspace.",
        "failure_type": {
          "primary": "environment",
          "secondary_tags": [
            "environment_mismatch",
            "tool_usage_mismatch"
          ]
        }
      },
      {
        "failed_check": "Skill must preserve the helper pipeline semantics (especially stock filter) or fail fast when it cannot.",
        "actual_behavior": "Agent improvised custom pandas and heuristics for stock filtering after helper scripts were missing, then proceeded to final answers.",
        "likely_cause": "No bounded fallback rule and no guardrails that prohibit semantic drift when helper code is unavailable.",
        "failure_type": {
          "primary": "method",
          "secondary_tags": [
            "wrong_abstraction_level",
            "false_certainty"
          ]
        }
      }
    ],
    "actual_behavior": "The skill prescribed non-existent helper script paths, forcing ad-hoc analysis and producing results with unverified semantics.",
    "likely_cause": "Missing environment grounding: no repo/tool discovery, no preflight checks, and no safe fallback boundaries.",
    "failure_type": {
      "primary": "environment",
      "secondary_tags": [
        "environment_mismatch",
        "overfit_or_hardcode",
        "verification_gap"
      ]
    }
  },
  "preserve_ledger": {
    "passed_checks": [
      "The skill correctly distinguishes Total AUM vs Total number of holdings vs Number of stock holdings.",
      "For quarter-over-quarter ranking by dollar-value increase, the skill correctly points to taking CUSIPs from the helper's Top Buys output and preserving order.",
      "The skill provides a clear custom-code outline (group by CUSIP, sum VALUE, outer-join, compute ABS_CHANGE, keep positive, sort desc) as a backup conceptual pipeline."
    ],
    "successful_choices_to_keep": [
      "Use helper-defined TITLEOFCLASS stock filter semantics; do not broaden stock universe.",
      "When asked for number of stocks, use the helper's stock-holdings count rather than total rows."
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "First revision attempt; no repeated failure sequence available.",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "Locate required helper scripts by searching from the skill directory upward and/or within the current workspace, then run each helper with --help (or a minimal invocation) to confirm it executes before using it for analysis.",
      "evidence": "Observable evidence includes: resolved absolute paths for one_fund_analysis.py and holding_analysis.py, a successful exit code from the --help/minimal run, and presence of expected output headings/fields (e.g., Total AUM / Number of stock holdings / Top Buys).",
      "placement": "At the start of any analysis workflow, before selecting accession numbers or computing outputs."
    },
    {
      "action": "After producing any requested artifact at a task-specified path, perform a final existence and readability check on that exact path (stat + load/parse) before claiming completion.",
      "evidence": "Observable evidence includes: the file exists at the exact required path, is non-empty, and can be opened/parsed according to the declared schema (e.g., JSON loads and required keys present).",
      "placement": "Immediately after writing the final output file."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "High: makes the skill executable across environments by discovering helper locations, adds fail-fast guards to prevent semantic drift, and adds a bounded fallback branch for missing tools.",
    "expected_failed_assertions_reduced": [
      "Missing helper scripts / wrong path assumptions",
      "False certainty from proceeding with unverified custom heuristics when helper semantics are required"
    ],
    "preserve_risk": "low"
  }
}
```

---
name: 13f-analyzer
description: Perform various data analysis on SEC 13-F and obtain some insights of fund activities such as number of holdings, AUM, and change of holdings between two quarters.
---

## Overview

The helpers define the stock-selection and aggregation semantics for this skill.
Do not silently broaden their stock universe when reproducing their results.

This skill assumes there are helper scripts available somewhere in the workspace
(often near this SKILL.md). Do not assume the current working directory is the
repo root and do not hard-code relative paths like ./scripts/....

### Preflight: discover inputs and helper scripts (must pass before analysis)

1. Confirm quarter data roots exist (paths are task-provided or discovered):
   - Check that both quarter directories exist and are readable.
   - If the task provides explicit paths, use those exact paths; do not move data.

2. Discover helper script locations:
   - Starting from the directory containing this SKILL.md, search upward a small
     number of parents and/or within the current workspace for:
       - one_fund_analysis.py
       - holding_analysis.py
   - Record the resolved absolute paths for both scripts.
   - Fail fast if either script cannot be found.

3. Verify the helpers run:
   - Run each script with --help (preferred) or a minimal no-write invocation.
   - Proceed only if the command exits successfully.

Bounded fallback if helpers are missing or cannot run:
- Do not proceed with ad-hoc analysis that invents a stock filter.
- Instead, stop and surface the failure (missing scripts / cannot execute).
- Only proceed with a manual pipeline if you can first inspect and replicate the
  helper's stock filter logic from the helper source code found in the workspace.
  If you cannot locate the filter logic, do not claim results that depend on it.

### Analyze the holding summary of a particular fund in one quarter

Procedure:
1. Ensure preflight completed and you have the absolute path to one_fund_analysis.py.
2. Run the helper for the requested quarter and accession number:
   - Use the quarter identifier expected by the helper (discover via --help).
   - If the helper expects a data root argument, pass the discovered quarter path.

Example shape (do not hard-code the relative script path):
```bash
python3 /abs/path/to/one_fund_analysis.py \
  --accession_number <accession> \
  --quarter <quarter_id>
```

Checkpoint: interpret printed fields precisely:
- "Total AUM" is the fund AUM across all reported holdings.
- "Total number of holdings" counts all reported holding rows.
- "Number of stock holdings" counts rows remaining after the helper's stock
  TITLEOFCLASS filter. When a question asks how many stocks the fund holds,
  use this field (not total holdings, TABLEENTRYTOTAL, or unique CUSIPs).

If the helper output does not contain these fields (or names differ), do not
guess. Re-run with --help, inspect the script, or stop.

### Analyze the change of holdings between two quarters for one fund

Procedure:
1. Ensure preflight completed and you have one_fund_analysis.py.
2. Obtain the accession number for each quarter independently (do not reuse
   across quarters).
3. Run the helper comparison mode using the current and baseline quarters and
   their accession numbers. Use the option names discovered via --help.

Example shape (option names may vary; discover first):
```bash
python3 /abs/path/to/one_fund_analysis.py \
  --quarter <current_quarter_id> \
  --accession_number <current_accession> \
  --baseline_quarter <baseline_quarter_id> \
  --baseline_accession_number <baseline_accession>
```

Checkpoint: for a request ranked by dollar-value increase:
- Take the requested number of CUSIPs from the beginning of the helper's
  "Top Buys" output, preserving the printed order.
- Do not rank by share-count change, percentage change, or an unfiltered table.

If you must reproduce the comparison in custom code (only after confirming the
helper's stock filter logic from source), preserve the helper pipeline exactly:
1. In each quarter, select the requested accession number and apply the same
   stock TITLEOFCLASS filter used by the helper.
2. Group each filtered quarter by CUSIP and sum VALUE.
3. Outer-join the two quarters and fill missing current/baseline values with 0.
4. Compute ABS_CHANGE = current VALUE - baseline VALUE.
5. Keep positive changes and sort ABS_CHANGE descending.

Before returning an answer, verify that the requested top-k contains exactly k
unique CUSIP strings in the printed order.

### Analyze which funds hold a stock the most

Procedure:
1. Ensure preflight completed and you have holding_analysis.py.
2. Run the helper for the requested quarter, CUSIP, and topk:

Example shape:
```bash
python3 /abs/path/to/holding_analysis.py \
  --cusip <stock_cusip> \
  --quarter <quarter_id> \
  --topk <k>
```

Checkpoint:
- Use the printed ranking as-is (highest notional value first), unless the task
  explicitly requests a different metric.
- If the helper output is ambiguous about value units, do not infer; inspect
  helper documentation/source.

### Output safety (when the task requires writing files)

If the task requires writing a result artifact to an exact path:
1. Write only to the task-specified path.
2. Immediately verify existence and readability at that exact path (e.g., stat
   and load/parse). Do not claim completion if the check fails.