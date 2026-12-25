REVISION_TRACE_JSON
{
  "verifier_contract": {
    "required_output_paths": [],
    "required_schemas": [
      "Quarter dataset directory contains COVERPAGE.tsv (fund metadata) and INFOTABLE.tsv (holdings) with stable key ACCESSION_NUMBER."
    ],
    "numeric_thresholds": [],
    "pass_fail_assertions": [
      "Fuzzy fund search returns at least one candidate with an ACCESSION_NUMBER that exists in the same quarter's INFOTABLE.tsv.",
      "Selected stock CUSIP is normalized to uppercase and is present in the quarter's INFOTABLE.tsv as a non-option/common position when required."
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      "Skill prescribes helper scripts at scripts/search_fund.py and scripts/search_stock_cusip.py with a --quarter flag without validating they exist in the current environment.",
      "Skill does not define an environment-grounded, file-and-column-based fuzzy search workflow over the provided COVERPAGE.tsv and INFOTABLE.tsv."
    ],
    "actual_behavior": "Agent had to bypass the skill and implement ad-hoc fuzzy matching directly over /root/<quarter> TSVs.",
    "likely_cause": "Environment mismatch (missing/unknown helper scripts) and wrong abstraction level (examples without executable checkpoints on the provided TSV artifacts).",
    "failure_type": {
      "primary": "environment",
      "secondary_tags": [
        "environment_mismatch",
        "wrong_abstraction_level",
        "over_generality",
        "false_certainty"
      ]
    }
  },
  "preserve_ledger": {
    "passed_checks": [
      "CUSIP normalization guidance (uppercase) is correct.",
      "Admonition to avoid substituting option positions (PUT/CALL) for common equity intent is correct."
    ],
    "successful_choices_to_keep": [
      "Verify selected identifiers against INFOTABLE presence before using them for downstream calculations."
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "First revision attempt; no repeated failure evidence.",
    "escalation_action": ""
  },
  "execution_anchors": [
    {
      "action": "Discover quarter directory, then verify readable COVERPAGE.tsv and INFOTABLE.tsv exist; load a small sample and assert required columns are present before fuzzy matching.",
      "evidence": "ls/find shows files; python reads TSV and prints column names including ACCESSION_NUMBER and FILINGMANAGER_NAME; head() shows non-empty rows.",
      "placement": "Procedure: Checkpoint 1 (Discover inputs) and Checkpoint 2 (Validate schema)."
    },
    {
      "action": "After selecting a fund candidate by fuzzy score, validate that its ACCESSION_NUMBER yields at least one row in INFOTABLE.tsv; if not, backtrack to next candidate.",
      "evidence": "Filtered INFOTABLE row count > 0 for the chosen ACCESSION_NUMBER.",
      "placement": "Procedure: Checkpoint 4 (Select and validate match)."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "Higher reuse and fewer environment-specific failures by grounding fuzzy search in the provided quarter TSVs with explicit checkpoints and fallbacks, while still optionally using helper scripts if present.",
    "expected_failed_assertions_reduced": [
      "Missing helper script/path failures",
      "Wrong/missing accession number leading to empty holdings",
      "CUSIP chosen that is not present in holdings or is option-only"
    ],
    "preserve_risk": "low"
  }
}
```

```markdown
---
name: fuzzy-name-search
description: This skill enables fuzzy search of 13F fund metadata (to get accession numbers) and stock CUSIPs, grounded in the current workspace. It prefers provided quarter TSVs (COVERPAGE.tsv, INFOTABLE.tsv) and only uses helper scripts if they are discovered to exist.
---

## Overview

Use this when you must map an imprecise fund name to an ACCESSION_NUMBER (via COVERPAGE.tsv), or map a stock name to a likely CUSIP (then verify it exists in holdings). The workflow is checkpointed: discover inputs, validate schema, fuzzy match, validate against holdings, then return the identifier(s).

## Usage

### Checkpoint 1: Discover available search route (do not assume helper scripts exist)

1. Identify the quarter dataset directory/directories supplied by the task (for example, /root/<quarter>).
2. In each quarter directory, check for:
   - COVERPAGE.tsv
   - INFOTABLE.tsv

If both TSVs exist and are readable, use the TSV-based workflow below.
If they do not exist, then and only then:
- Search the repository for a fund/stock search helper (for example, find . -maxdepth 4 -type f -name "search_fund.py" -o -name "search_stock_cusip.py"), and inspect its --help output before calling it.

Checkpoint evidence: you can list the files and read the first line of each TSV without errors.

### Checkpoint 2: Validate minimum schema before fuzzy matching (fail fast)

Before running any fuzzy match, confirm these columns exist:

COVERPAGE.tsv must include:
- ACCESSION_NUMBER
- FILINGMANAGER_NAME
Optionally useful (do not require): REPORTCALENDARORQUARTER, FORM13FFILENUMBER

INFOTABLE.tsv must include:
- ACCESSION_NUMBER
- CUSIP
- VALUE
Optionally useful for equity-vs-option filtering: PUTCALL (or similar)

If columns are missing or renamed, print the available columns and adapt the column names by discovery (do not guess silently). If you cannot map columns reliably, stop and request clarification.

Checkpoint evidence: printing dataframe columns shows the required fields are present or you have an explicit mapping.

### Checkpoint 3: Fuzzy search a fund name in COVERPAGE.tsv (TSV-based, platform-agnostic)

Goal: produce a ranked list of candidate funds with ACCESSION_NUMBER.

Procedure:
1. Normalize the query and candidate names:
   - lowercase
   - collapse repeated whitespace
   - strip punctuation where safe (keep alphanumerics and spaces)
2. Score similarity between query and each FILINGMANAGER_NAME.
   - Prefer a deterministic scorer available in the environment:
     - If rapidfuzz is installed, use token_set_ratio (or similar).
     - Else use Python stdlib difflib.SequenceMatcher ratio.
3. Sort by score descending and take topk (for example 10).
4. Display for each candidate:
   - rank, score
   - ACCESSION_NUMBER
   - original FILINGMANAGER_NAME
   - any available date/quarter field to disambiguate

Decision point: if the top 1-2 candidates are close in score or the names are ambiguous (for example, "Advisors" vs "Associates"), do not pick blindly. Carry multiple candidates into the next checkpoint and validate them against holdings.

Checkpoint evidence: printed ranked candidates with scores and accession numbers.

### Checkpoint 4: Validate selected fund match using INFOTABLE.tsv (prevents false certainty)

For each candidate ACCESSION_NUMBER (starting from best score):
1. Filter INFOTABLE.tsv to rows where ACCESSION_NUMBER matches exactly.
2. If the filtered holdings row count is zero, reject that candidate and try the next.
3. If multiple candidates have non-empty holdings, prefer the candidate whose manager name best matches the query and has plausible reporting date for the requested quarter (if available).

Checkpoint evidence: a chosen ACCESSION_NUMBER with holdings_count > 0 for the same quarter dataset.

### Exact search a fund using accession number (TSV-based)

If you already have ACCESSION_NUMBER:
1. Filter COVERPAGE.tsv to that exact accession number.
2. If no rows, confirm you are using the correct quarter directory; do not switch quarters silently.
3. Validate the accession number also appears in INFOTABLE.tsv (holdings_count > 0) before using it for downstream computations.

Checkpoint evidence: exactly one coverpage match (or a small known number) and non-empty holdings.

### Fuzzy search a stock using its name (CUSIP discovery with holdings validation)

This is inherently ambiguous (multiple share classes, ADRs, or duplicate labels). Use a two-step approach:

Step A: Generate CUSIP candidates from actual holdings (preferred when the task is about a specific quarter)
1. From the quarter's INFOTABLE.tsv, build a table of distinct (CUSIP, issuer/name fields if present).
2. If issuer/name fields are present, fuzzy match the query against them.
3. Otherwise, you can only validate CUSIPs after you get a candidate CUSIP from another source; do not fabricate CUSIPs.

Step B: Validate the chosen CUSIP in holdings
1. Normalize CUSIP to uppercase.
2. Confirm the CUSIP exists in INFOTABLE.tsv for the intended quarter.
3. If the dataset includes PUTCALL (or an equivalent flag), and the request is for the underlying stock (common equity), then:
   - Prefer rows where PUTCALL is empty/null (non-option).
   - Do not substitute a Call or Put position for the underlying common equity unless the task explicitly requests options.

Decision point: if the name maps only to option rows for that CUSIP (no non-option rows), report ambiguity and search for an alternative CUSIP/name variant rather than proceeding.

Checkpoint evidence: at least one INFOTABLE row for the (quarter, CUSIP) with appropriate non-option filtering applied.

### Fallbacks and safety constraints (apply throughout)

- Do not hard-code repo-relative script paths or CLI flags. Always discover tool availability (file exists, runnable, --help matches expected flags) before using.
- Do not assume a fixed delimiter beyond what you verify (TSV expected, but confirm by reading).
- Do not proceed with a selected ACCESSION_NUMBER or CUSIP unless you have verifier-visible evidence from the quarter's INFOTABLE.tsv that it exists (row count > 0).
- When ambiguous, prefer producing a short ranked candidate list with evidence over committing to an unvalidated single answer.