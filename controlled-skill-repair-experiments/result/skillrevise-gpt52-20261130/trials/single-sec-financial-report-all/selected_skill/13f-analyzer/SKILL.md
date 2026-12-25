```json
{
  "verifier_contract": {
    "required_output_paths": [],
    "required_schemas": [],
    "numeric_thresholds": [],
    "pass_fail_assertions": [
      "Procedure must be executable in the actual environment: referenced helper scripts/paths must be discovered/validated before use.",
      "Single-quarter fund summary must yield AUM and a well-defined 'number of stocks held' consistent with 13F table semantics.",
      "Cross-quarter comparison must compute 'top buys' as positive VALUE delta by CUSIP between the two quarters for the same manager/fund filing (matched via accession numbers).",
      "Stock-to-fund analysis must return top holders by share value for a target CUSIP in a specified quarter."
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      "Hard-coded helper script paths (scripts/one_fund_analysis.py, scripts/holding_analysis.py) not found at runtime, making skill non-executable.",
      "Missing explicit counting conventions for 'how many stocks are held' and unclear handling of options/PUTCALL rows.",
      "Missing explicit cross-quarter 'Top Buys' computation steps (join keys, delta definition, ranking basis)."
    ],
    "actual_behavior": "The skill instructed running non-existent/incorrectly pathed scripts, forcing ad-hoc TSV processing. The workflow lacked checkpoints to validate accession selection, metric definitions, and cross-quarter delta logic.",
    "likely_cause": "Environment mismatch (scripts not present or moved) plus over-general procedure that delegates critical definitions to opaque scripts without specifying verification-aligned computations.",
    "failure_type": {
      "primary": "environment",
      "secondary_tags": [
        "verification_gap",
        "method",
        "overfit_or_hardcode"
      ]
    }
  },
  "preserve_ledger": {
    "passed_checks": [],
    "successful_choices_to_keep": [
      "Keep the high-level decomposition: (1) fund single-quarter summary, (2) cross-quarter fund change, (3) stock holder ranking by quarter."
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "First revision attempt; no repeated primary failure across attempts.",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "Discover the dataset schema and locate COVERPAGE and holdings tables under the given quarter directory before running any analysis; record the discovered file paths and a 1-row header sample (e.g., via head) to confirm column names (ACCESSION_NUMBER, CUSIP, VALUE, SHRSORPRNTPRNCPLAMT, PUTCALL, etc.).",
      "evidence": "A printed list of candidate files plus a header line confirming required columns exist; if missing, a controlled fallback search (find/grep) identifies alternate filenames.",
      "placement": "At the start of every workflow section (single-quarter, cross-quarter, and stock holder analysis)."
    },
    {
      "action": "Before finalizing any computed metric, run a sanity-check query that the chosen accession_number exists in COVERPAGE and that the number of holdings rows for that accession_number is > 0 (after filtering non-common-stock rows).",
      "evidence": "Counts printed for (a) COVERPAGE match rows, (b) raw holdings rows, (c) filtered holdings rows; abort if counts are zero or ambiguous.",
      "placement": "After fuzzy-search selection and before computing AUM/holdings or deltas."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "Skill becomes executable despite missing helper scripts by grounding to discovered on-disk files and providing a TSV-first fallback with explicit definitions and checkpoints for accession selection, AUM, holdings count, top buys, and top holders.",
    "expected_failed_assertions_reduced": [
      "Missing/incorrect helper script path failures",
      "Wrong 'number of stocks' convention due to options/PUTCALL inclusion",
      "Incorrect top-buys ranking due to undefined join/delta rules"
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

This skill analyzes locally downloaded 13F datasets stored under quarter directories (e.g., 2025-q2, 2025-q3). Do not assume helper scripts exist or that filenames are fixed. Always discover files and validate columns before computing metrics.

Key definitions used by this skill (to avoid ambiguity):
- accession_number: unique filing identifier used to join COVERPAGE to holdings rows.
- AUM for a filing: sum of holding VALUE across filtered common-stock rows for that accession_number (units as stored in the dataset). If the dataset provides a precomputed total field in a summary table, prefer recomputing from holdings unless you verify the field definition matches.
- number of stocks held: count of distinct CUSIP across filtered common-stock rows for that accession_number.
- filtered common-stock rows: exclude rows where PUTCALL is non-empty (options) and exclude non-equity lines if a column indicates instrument type; if no such column exists, apply the PUTCALL filter at minimum.

### Shared discovery and validation checkpoint (run before any analysis)

1. Validate quarter directories exist (do not proceed if missing):
- Confirm the provided quarter directories are readable and non-empty.

2. Discover dataset files (do not hard-code names):
- Search within the quarter directory for likely COVERPAGE and holdings tables:
  - COVERPAGE candidates: filenames containing "cover" (case-insensitive)
  - Holdings candidates: filenames containing "info", "holding", or "table" (case-insensitive)
- For each candidate, preview the header row to confirm required columns exist.

3. Required columns (minimum):
- COVERPAGE table must contain a manager name field and an accession_number field (exact column names may vary; verify by header).
- Holdings table must contain accession_number, CUSIP, VALUE, and a shares/principal column; for filtering, PUTCALL should exist if options are present.

If required columns are not found, broaden the search (deeper find, different filename patterns) rather than guessing paths.

Execution anchor (place here): print discovered file paths and a header sample for each chosen file; abort if columns are missing.

### Obtain a fund accession_number via fuzzy search on COVERPAGE (quarter-specific)

Goal: given an input fund/manager name string, select the best matching COVERPAGE row(s) for that quarter and extract accession_number.

Procedure:
1. Load the COVERPAGE table for the target quarter.
2. Normalize text for matching:
- Lowercase
- Collapse repeated whitespace
- Compare against both manager name and any "company name" fields if present.
3. Generate top-N candidates (N >= 5) by a fuzzy score (or token containment if no fuzzy library is available).
4. Decision point: select a match only if:
- The best candidate has clear token overlap with the query (at least one distinctive token besides generic terms like "capital", "partners", "management"), AND
- The score gap between rank-1 and rank-2 is non-trivial (or rank-2 is clearly a different entity by name tokens).
If ambiguous, widen evidence: also compare address/city/state or other identifiers present in COVERPAGE, and require a human-readable confirmation step in the workflow output (do not silently pick).

Checkpoint:
- Print the selected COVERPAGE row fields used for selection and the accession_number.
- Print how many COVERPAGE rows matched the filter; abort if 0, or if >1 and ambiguity is unresolved.

### Analyze the holding summary of a particular fund in one quarter (AUM and number of stocks)

Inputs:
- quarter directory (e.g., 2025-q3)
- accession_number (obtained via COVERPAGE fuzzy search)

Procedure:
1. Discovery checkpoint:
- Locate holdings table(s) for the quarter and verify required columns.
2. Validate accession_number exists:
- Confirm the accession_number appears in holdings; abort if not found.
3. Filter holdings rows for that accession_number:
- Exclude options: drop rows where PUTCALL is present and non-empty.
- If an instrument/type column exists, restrict to common stock (do not guess codes; only filter by values you can observe in the data).
4. Compute metrics:
- AUM = sum(VALUE) over filtered rows.
- number of stocks held = count distinct CUSIP over filtered rows.
5. Sanity checks (abort if violated):
- Filtered row count must be > 0.
- AUM must be non-negative.
- Distinct CUSIP count must be <= filtered row count.

Execution anchor (place before returning numbers):
- Print counts: raw rows for accession_number, filtered rows, distinct CUSIPs, and the computed AUM.

Fallback if no helper scripts/libraries:
- Use a simple tabular reader available in the environment (prefer pandas if installed; otherwise use csv module). Detect delimiter by sampling (comma vs tab vs pipe) rather than assuming.

### Analyze the change of holdings between two quarters (Top Buys by VALUE delta)

Inputs:
- quarter_new (e.g., 2025-q3) and accession_number_new
- quarter_old (e.g., 2025-q2) and accession_number_old
- topk (e.g., 5)

Procedure:
1. Discovery checkpoint for BOTH quarters:
- Locate holdings tables and verify columns are compatible (CUSIP, VALUE, accession_number, PUTCALL if present).
2. Validate both accession numbers:
- Confirm each accession exists in its quarter holdings and has > 0 filtered rows.
3. Build comparable holdings views:
- For each quarter: filter rows to the accession_number and exclude options via PUTCALL non-empty rule.
- Aggregate by CUSIP within each quarter:
  - value_q = sum(VALUE) per CUSIP
4. Join and compute delta:
- Full outer join on CUSIP.
- Missing values treated as 0.
- delta = value_new - value_old
5. Rank Top Buys:
- Keep only CUSIPs with delta > 0.
- Sort by delta descending.
- Output topk CUSIPs.

Checkpoints:
- Print how many CUSIPs are in old, new, and joined sets.
- Print the topk rows with CUSIP, value_old, value_new, delta for spot-checking.
- If fewer than topk positive deltas exist, return all available positive deltas and record the shortfall in the workflow output.

Strict constraints:
- Do not mix accession_number across quarters; always use quarter-specific accession_number from COVERPAGE for that quarter.
- Do not compute deltas on raw rows without aggregating by CUSIP first (prevents duplicate-line inflation).

### Analyze which funds hold a stock to the most extent (top holders by share value)

Inputs:
- quarter (e.g., 2025-q3)
- target CUSIP
- topk (e.g., 10)

Procedure:
1. Discovery checkpoint:
- Locate holdings and COVERPAGE tables for the quarter and confirm joinability via accession_number.
2. Filter holdings:
- Restrict to rows where CUSIP == target CUSIP.
- Exclude options via PUTCALL non-empty rule.
3. Aggregate by accession_number:
- holder_value = sum(VALUE) per accession_number.
4. Join to COVERPAGE to get manager/fund name:
- Map accession_number -> manager name using COVERPAGE.
- If multiple COVERPAGE rows per accession_number, treat as data issue and pick the exact matching accession_number row(s) only.
5. Rank and return:
- Sort descending by holder_value, take topk.
- Output manager names (and optionally values for audit during execution, but keep the final payload to required fields if a downstream task demands it).

Checkpoint:
- Print how many holdings rows matched the CUSIP, and how many accession_numbers successfully mapped to names; abort if mapping rate is unexpectedly low (e.g., 0 mapped).

### Optional helper scripts (use only if discovered)

If a repository provides helper utilities, you may use them only after verifying they exist and match the dataset layout:
- First, locate candidate scripts by searching under the current working directory/repo root.
- Read the script help output (e.g., --help) to confirm required arguments and expected quarter identifiers.
- Run a small dry-run (help or a minimal query) before full execution.

Do not hard-code script paths like scripts/one_fund_analysis.py unless you have verified the file exists at that path in the current environment.