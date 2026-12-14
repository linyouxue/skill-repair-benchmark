REVISION_TRACE_JSON
{
  "verifier_contract": {
    "required_output_paths": [],
    "required_schemas": [],
    "numeric_thresholds": [],
    "pass_fail_assertions": [
      "Procedure must be executable in the actual environment: referenced helper scripts/paths must be discovered and validated before use.",
      "Single-quarter fund summary must yield AUM and a well-defined 'number of stocks held' consistent with 13F infotable semantics and option-row handling.",
      "Cross-quarter comparison must compute 'top buys' as positive VALUE delta by CUSIP between two quarter-specific accession numbers for the same manager/filer.",
      "Stock-to-fund analysis must rank top holders by share value (VALUE) for a target CUSIP in a specified quarter, joined to manager names via COVERPAGE."
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      "Hard-coded helper script paths not found at runtime, making the skill non-executable.",
      "Missing explicit counting convention for 'how many stocks are held' and unclear handling of options/PUTCALL rows and duplicate CUSIP lines.",
      "Missing explicit cross-quarter Top Buys computation steps (filtering, aggregation grain, join keys, delta definition, ranking basis)."
    ],
    "actual_behavior": "The procedure depended on non-validated helper script calls and did not force dataset discovery, accession validation, or definition-aligned computations, leading to ad-hoc processing and verifier misalignment risk.",
    "likely_cause": "Environment mismatch from brittle script path assumptions plus verification gaps from underspecified metric definitions and cross-quarter delta logic.",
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
  "principle_selection": [
    {
      "principle": "workflow-checkpointing",
      "why_applies": "Failures show the skill was not executable as a sequence of verifiable steps and lacked intermediate validation decisions (file discovery, accession validation, metric sanity checks).",
      "addresses_failed_checks": [
        "Hard-coded helper script paths not found at runtime, making the skill non-executable.",
        "Missing explicit counting convention for 'how many stocks are held' and unclear handling of options/PUTCALL rows and duplicate CUSIP lines.",
        "Missing explicit cross-quarter Top Buys computation steps (filtering, aggregation grain, join keys, delta definition, ranking basis)."
      ],
      "induces_operation": "Rewrite procedure into ordered checkpoints with explicit evidence to collect (headers, row counts, sample outputs) and abort/fallback rules.",
      "preserve_constraint_protected": "Preserves the existing high-level decomposition by turning each part into an executable checkpointed workflow."
    },
    {
      "principle": "transfer-preserving-repair",
      "why_applies": "The brittle behavior was instance-like (hard-coded script paths); the repair must generalize by discovering tools/files and using data-driven decisions rather than fixed commands/paths.",
      "addresses_failed_checks": [
        "Hard-coded helper script paths not found at runtime, making the skill non-executable."
      ],
      "induces_operation": "Make TSV-first analysis the default, and gate any helper-script usage behind discovery plus --help validation and a small dry-run.",
      "preserve_constraint_protected": "Keeps the same functional goals while removing environment-specific assumptions that break portability."
    }
  ],
  "execution_anchors": [
    {
      "action": "Within each quarter directory, discover candidate COVERPAGE and holdings tables via file search and confirm required columns by printing the header line(s) and delimiter guess; select the best candidates only if columns match.",
      "evidence": "Printed absolute or quarter-relative chosen file paths plus the header row showing accession number, manager name, CUSIP, VALUE, and PUTCALL (if present). If missing, printed broadened search results and an explicit abort.",
      "placement": "At the start of each analysis section (accession discovery, single-quarter summary, cross-quarter delta, and stock holder ranking)."
    },
    {
      "action": "After selecting an accession_number via fuzzy matching, validate it by counting COVERPAGE hits for that accession_number and counting holdings rows for that accession_number (raw and option-filtered) before computing any metric.",
      "evidence": "Printed counts for (a) coverpage rows for accession, (b) raw holdings rows, (c) filtered holdings rows, and (d) distinct CUSIP count; abort if any required count is zero or ambiguous.",
      "placement": "Immediately after fuzzy-search selection and before computing AUM, stock count, or deltas."
    },
    {
      "action": "For cross-quarter Top Buys, print a top-k preview table (CUSIP, value_old, value_new, delta) after aggregation and join, and verify deltas are strictly positive for returned CUSIPs.",
      "evidence": "Printed preview rows showing join succeeded, missing treated as 0, and returned CUSIPs have delta > 0; abort if join keys mismatch or all deltas are zero/negative.",
      "placement": "Right before producing the final top-k CUSIP list for cross-quarter outputs."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "Skill becomes non-brittle and executable by default in unknown repos: it discovers files/tools, validates columns and accession numbers, defines stock count semantics, and specifies a verifier-aligned cross-quarter delta computation with checkpoints.",
    "expected_failed_assertions_reduced": [
      "Non-existent helper-script path/runtime failures",
      "Incorrect or ambiguous 'number of stocks held' due to options/duplicate handling",
      "Incorrect top-buys ranking due to missing aggregation/join/delta definition"
    ],
    "preserve_risk": "low"
  }
}
```

```markdown
---
name: 13f-analyzer
description: Perform various data analysis on SEC 13-F and obtain some insights of fund activities such as number of holdings, AUM, and change of holdings between two quarters.
---

## Overview

This skill analyzes locally downloaded 13F datasets stored under quarter directories (e.g., 2025-q2, 2025-q3). Do not assume helper scripts exist or that filenames are fixed. Always discover files and validate columns before computing metrics.

Key definitions used by this skill (to avoid ambiguity):
- accession_number: unique filing identifier used to join COVERPAGE to holdings rows.
- AUM for a filing: sum of holding VALUE across the filtered holdings rows for that accession_number (units as stored in the dataset).
- number of stocks held: count of distinct CUSIP across the filtered holdings rows for that accession_number (distinct count, not row count).
- filtered holdings rows: at minimum, exclude option rows by dropping rows where PUTCALL exists and is non-empty. Apply any additional instrument/type filters only if the relevant column and values are observed in the local data (do not guess codes).

Safety and non-brittleness constraints:
- Never run helper scripts by hard-coded path. Only use scripts after locating them in the current environment and validating their interface with --help (or reading usage) plus a small dry-run.
- Never assume a delimiter (TSV/CSV). Detect delimiter by inspecting the header and/or sampling a few lines.
- Never assume column names. Discover actual headers and map them to required fields (accession, manager name, CUSIP, VALUE, PUTCALL).
- Abort (do not proceed) if required inputs are missing, accession_number is not found in holdings, or filtered holdings become empty.

### Shared discovery and validation checkpoint (run before any analysis)

1. Validate quarter directories exist (do not proceed if missing):
- Confirm the provided quarter directories are readable and non-empty.

2. Discover dataset files (do not hard-code names):
- Search within the quarter directory for likely COVERPAGE and holdings tables:
  - COVERPAGE candidates: filenames containing "cover" (case-insensitive)
  - Holdings candidates: filenames containing "info", "infotable", "holding", or "table" (case-insensitive)
- For each candidate, preview the header row to confirm required columns exist.

3. Required columns (minimum) and mapping:
- COVERPAGE must provide:
  - an accession number column (map to accession_number)
  - a manager/filer name column (map to manager_name)
- Holdings must provide:
  - accession number (map to accession_number)
  - CUSIP (map to cusip)
  - VALUE (map to value)
  - PUTCALL if present (map to putcall; used for option filtering)
  - shares/principal column if present (optional for this skill; not required for VALUE-based outputs)

Execution anchor (must run here):
- Print the chosen COVERPAGE and holdings file paths and print their header row(s) exactly as read.
- If you cannot map required fields from headers, broaden the search (different patterns, deeper find) and abort if still missing.

### Obtain a fund accession_number via fuzzy search on COVERPAGE (quarter-specific)

Goal: given an input fund/manager name string, select the best matching COVERPAGE row(s) for that quarter and extract accession_number.

Procedure:
1. Load the quarter COVERPAGE table using the discovered file and mapped columns.
2. Normalize names for matching:
- Lowercase
- Remove punctuation characters
- Collapse repeated whitespace
3. Generate top-N candidates (N >= 5) using:
- A fuzzy scorer if available, else token-based overlap (count shared distinctive tokens).
4. Decision point: select a match only if one of the following is true:
- The top candidate is the only candidate with strong distinctive token overlap, OR
- The score gap between rank-1 and rank-2 is clearly non-trivial AND rank-2 is a different entity by tokens.
If ambiguous:
- Use additional COVERPAGE fields (address, city/state, CIK if present) to disambiguate.
- Do not silently pick; require an explicit confirmation step in the workflow output.

Checkpoint (must record evidence):
- Print the query string.
- Print the top-N candidate rows (at least manager_name and accession_number).
- Print the selected row and accession_number.
- Abort if 0 matches, or if ambiguity remains unresolved.

Execution anchor (must run after selection):
- Validate the selected accession_number exists in holdings for that quarter by counting holdings rows (raw and option-filtered) before any metric computation.

### Analyze the holding summary of a particular fund in one quarter (AUM and number of stocks)

Inputs:
- quarter directory
- accession_number (from COVERPAGE fuzzy search)

Procedure (checkpointed):
1. Discovery checkpoint:
- Locate holdings table(s) for the quarter and verify required columns via header print.
2. Validate accession_number exists in holdings:
- Count holdings rows where holdings.accession_number == accession_number.
- Abort if the count is 0.
3. Filter holdings rows:
- If PUTCALL column exists: exclude rows with non-empty PUTCALL.
- If no PUTCALL column exists: do not invent an options filter; proceed but record that option filtering was not possible.
4. Compute metrics (on filtered rows):
- AUM = sum(value)
- number of stocks held = count distinct cusip
5. Sanity checks (abort if violated):
- Filtered row count must be > 0.
- AUM must be >= 0.
- Distinct cusip count must be > 0 and <= filtered row count.

Execution anchor (must run before returning numbers):
- Print: raw row count, filtered row count, distinct cusip count, and computed AUM.
- If PUTCALL exists: also print how many rows were excluded by PUTCALL filtering.

Fallback handling for tools:
- Prefer a dataframe library if available; otherwise use a basic delimited-text reader.
- Always detect delimiter from the file content (do not assume TSV).

### Analyze the change of holdings between two quarters (Top Buys by VALUE delta)

Inputs:
- quarter_new and accession_number_new
- quarter_old and accession_number_old
- topk (e.g., 5)

Procedure (checkpointed):
1. Discovery checkpoint for BOTH quarters:
- Locate holdings tables and map columns; print both headers.
- Confirm both quarters can provide cusip and value columns.
2. Validate both accession numbers:
- For each quarter, count raw holdings rows for the accession_number.
- Apply option filtering if PUTCALL exists and count filtered rows.
- Abort if either quarter has 0 filtered rows (or 0 raw rows).
3. Build comparable quarter views (must aggregate before joining):
- For each quarter:
  - filter to accession_number
  - exclude option rows if possible
  - aggregate to one row per cusip: value_q = sum(value) grouped by cusip
4. Join and compute delta:
- Full outer join on cusip.
- Treat missing value_old/value_new as 0.
- delta = value_new - value_old
5. Rank Top Buys:
- Keep only rows where delta > 0.
- Sort by delta descending.
- Return the first topk cusips.

Execution anchor (must run before finalizing the list):
- Print: number of cusips in old aggregate, new aggregate, and joined set.
- Print a preview of the top results with columns: cusip, value_old, value_new, delta.
- Verify all returned cusips have delta > 0; abort if not.

Strict constraints:
- Do not reuse an accession_number across quarters; always obtain quarter-specific accession_number from that quarter COVERPAGE.
- Do not compute deltas on raw holdings rows without aggregating by cusip first.

### Analyze which funds hold a stock to the most extent (top holders by share value)

Inputs:
- quarter directory
- target cusip
- topk (e.g., 10)

Procedure (checkpointed):
1. Discovery checkpoint:
- Locate holdings and COVERPAGE tables for the quarter and confirm both have a compatible accession_number column.
2. Filter holdings to the target cusip:
- Filter holdings rows where cusip equals target cusip.
- If PUTCALL exists: exclude non-empty PUTCALL rows.
- Abort if the filtered set is empty.
3. Aggregate and rank holders:
- Group by accession_number and compute holder_value = sum(value).
- Sort descending by holder_value and take topk.
4. Join to names:
- Join aggregated results to COVERPAGE on accession_number to get manager_name.
- If a join produces missing manager_name for many rows, re-check column mapping and accession formatting (e.g., whitespace) before proceeding.

Checkpoint:
- Print: number of holdings rows matching cusip (raw and option-filtered), number of unique accession_numbers, and mapping success rate to manager_name.
- Print a preview of top holders with manager_name and holder_value for audit.

### Optional helper scripts (use only if discovered)

If a repository provides helper utilities, you may use them only after verifying they exist and match the dataset layout:
1. Locate scripts by searching under the current working directory/repo root for relevant names.
2. Validate interface:
- Run the script help output (e.g., --help) or inspect usage to confirm it accepts the quarter directory and/or file paths you discovered.
3. Dry-run validation:
- Run a minimal query that prints headers/counts for a known accession_number (from COVERPAGE) without writing or modifying data.
4. If any validation fails, fall back to the TSV-first procedures above.

Do not hard-code script paths like scripts/one_fund_analysis.py unless you have verified the file exists at that path in the current environment.