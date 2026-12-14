json
REVISION_TRACE_JSON
{
  "verifier_contract": {
    "required_output_paths": [],
    "required_schemas": [
      "Quarter dataset directory contains COVERPAGE.tsv (fund metadata) and INFOTABLE.tsv (holdings) joined by ACCESSION_NUMBER.",
      "COVERPAGE.tsv has columns: ACCESSION_NUMBER, FILINGMANAGER_NAME (or a discoverable equivalent).",
      "INFOTABLE.tsv has columns: ACCESSION_NUMBER, CUSIP, VALUE (or a discoverable equivalent).",
      "If present, an options indicator column (for example PUTCALL) distinguishes option rows from common equity rows."
    ],
    "numeric_thresholds": [],
    "pass_fail_assertions": [
      "Fund fuzzy search yields at least one candidate ACCESSION_NUMBER that produces holdings_count > 0 in the same quarter INFOTABLE.tsv.",
      "Any returned CUSIP is normalized to uppercase and verified present in the quarter INFOTABLE.tsv; if common equity intent, prefer non-option rows when an option flag exists.",
      "If helper scripts are used, they are discovered in the current workspace and their CLI interface is validated via --help before invocation."
    ]
  },
  "failure_ledger": {
    "failed_checks": [
      "Skill assumes specific helper script paths/flags without discovery or interface validation.",
      "Skill lacks an explicit, TSV-grounded, checkpointed procedure to fuzzy match funds/stocks and validate against quarter holdings."
    ],
    "actual_behavior": "Executor bypassed the skill and performed ad-hoc fuzzy matching directly on the quarter TSVs under /root/<quarter>.",
    "likely_cause": "Environment mismatch (helper scripts not guaranteed) plus wrong abstraction level (non-executable guidance rather than file/column grounded workflow with validation checkpoints).",
    "failure_type": {
      "primary": "environment",
      "secondary_tags": [
        "environment_mismatch",
        "wrong_abstraction_level",
        "over_generality",
        "verification_gap"
      ]
    }
  },
  "preserve_ledger": {
    "passed_checks": [
      "CUSIP normalization to uppercase.",
      "Guidance to avoid substituting option positions (PUT/CALL) when the intent is common equity."
    ],
    "successful_choices_to_keep": [
      "Validate selected identifiers against INFOTABLE presence before downstream calculations."
    ]
  },
  "repeated_failure_escalation": {
    "triggered": false,
    "reason": "First revision attempt; no repeated failure evidence.",
    "escalation_action": ""
  },
  "principle_selection": [
    {
      "principle": "workflow-checkpointing",
      "why_applies": "The prior skill was not executable end-to-end and did not force verifiable intermediate decisions.",
      "addresses_evidence": "Missing TSV-grounded fuzzy search workflow and missing validation checkpoints.",
      "concrete_operation": "Rewrite as ordered checkpoints: discover inputs, validate schema, match, validate against holdings, and recover/backtrack.",
      "preserve_constraint_protected": "Keeps the existing identifier validation behavior by making it mandatory and earlier."
    },
    {
      "principle": "trigger-noninterference",
      "why_applies": "Over-broad triggering and reliance on helpers can pollute context and cause harm when helpers do not exist.",
      "addresses_evidence": "Assumed scripts/flags; unnecessary steering away from direct TSV workflow.",
      "concrete_operation": "Narrow trigger: only use when mapping imprecise names to ACCESSION_NUMBER/CUSIP; add exclusion conditions and TSV-first route.",
      "preserve_constraint_protected": "Retains CUSIP normalization and option-avoidance while reducing environment-specific failures."
    },
    {
      "principle": "transfer-preserving-repair",
      "why_applies": "The previous approach embedded instance-like helper calls; needs a reusable decision rule.",
      "addresses_evidence": "Hard-coded helper script paths and unverified flags.",
      "concrete_operation": "Replace hard-coded paths with discovery + interface validation; default to TSV-based logic.",
      "preserve_constraint_protected": "Maintains the successful practice of validating identifiers in INFOTABLE before use."
    }
  ],
  "execution_anchors": [
    {
      "action": "Discover quarter directories from inputs; for each, confirm COVERPAGE.tsv and INFOTABLE.tsv exist and are readable; load 5-10 rows and print discovered columns to map required fields.",
      "evidence": "File listing shows both TSVs; a small read succeeds; printed columns include a mapped ACCESSION_NUMBER and manager name field; rows are non-empty.",
      "placement": "Checkpoint 1 (Discover inputs) and Checkpoint 2 (Validate schema)."
    },
    {
      "action": "After fuzzy ranking fund candidates, iterate candidates in score order and confirm holdings_count > 0 in the same quarter INFOTABLE.tsv; backtrack to next candidate on zero rows.",
      "evidence": "For chosen ACCESSION_NUMBER, filtered INFOTABLE row count is > 0; rejected candidates show 0.",
      "placement": "Checkpoint 4 (Select and validate match)."
    },
    {
      "action": "For any selected CUSIP, normalize to uppercase and verify presence in INFOTABLE; if an options flag exists and common equity is needed, filter out option rows and re-check presence.",
      "evidence": "Distinct CUSIPs contains the chosen value; non-option filtered row count > 0 when required.",
      "placement": "Stock/CUSIP workflow Step B (Validate in holdings)."
    }
  ],
  "acceptance_signals": {
    "expected_utility_improvement": "Substantially fewer environment/path failures and fewer wrong identifier selections by forcing TSV discovery + schema mapping + holdings-backed validation; still allows optional helper usage when proven available.",
    "expected_failed_assertions_reduced": [
      "Helper script/path/flag not found",
      "Selected ACCESSION_NUMBER not present in same-quarter holdings",
      "CUSIP not present in holdings or option-only when common equity intended"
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

Do not use this skill if you already have exact identifiers (ACCESSION_NUMBER or CUSIP) and only need aggregation; in that case, directly filter the TSVs and verify non-empty results.

## Usage

### Checkpoint 1: Discover available search route (TSV-first; do not assume helper scripts exist)

1. Determine which quarter dataset directory/directories you are supposed to use (from the task inputs).
2. For each quarter directory, check for these files (names are task-provided expectations, but verify they exist):
   - COVERPAGE.tsv
   - INFOTABLE.tsv
3. If both TSVs exist and are readable, use the TSV-based workflow below.
4. Only if one or both TSVs are missing/unreadable:
   - Discover potential helper tools by searching the workspace (for example, find files matching "*search*fund*.py" or "*search*cusip*.py").
   - Before running any discovered tool, run it with "--help" (or read its usage) and confirm expected flags and outputs. If the interface does not match what you need, do not call it.

Checkpoint evidence: directory listing shows COVERPAGE.tsv and INFOTABLE.tsv (preferred) and you can read the header/first row of each without errors, or you have identified a runnable helper and confirmed its CLI usage.

### Checkpoint 2: Validate minimum schema and map columns (fail fast)

Do not fuzzy match until you can map these required fields by inspecting actual columns:

From COVERPAGE.tsv, you need:
- accession column: ACCESSION_NUMBER (or an exact discovered equivalent)
- manager name column: FILINGMANAGER_NAME (or an exact discovered equivalent)

From INFOTABLE.tsv, you need:
- accession column: ACCESSION_NUMBER (or the same discovered equivalent used above)
- cusip column: CUSIP (or an equivalent)
- value column: VALUE (or an equivalent used for holdings value)
Optionally:
- option flag column: PUTCALL (or equivalent) to exclude options when needed

If required fields are not present under those exact names:
- Print available columns.
- Create an explicit mapping (for example, "accession_col = <discovered>").
- If you cannot unambiguously map a required field, stop and request clarification; do not guess silently.

Checkpoint evidence: you can print the mapped column names and show a small sample where accession values look consistent across both files.

### Checkpoint 3: Fuzzy search a fund name in COVERPAGE.tsv (TSV-based)

Goal: produce a ranked list of candidate managers with accession numbers.

Procedure:
1. Normalize query and candidate strings:
   - lowercase
   - collapse repeated whitespace
   - remove or replace punctuation with spaces (keep only alphanumerics and spaces)
2. Choose a deterministic similarity scorer available in the environment:
   - If a fuzzy library is installed (for example rapidfuzz), use a token-based score (for example token_set_ratio).
   - Else use Python stdlib difflib.SequenceMatcher ratio.
3. Score the query against each manager name, sort descending, and take top-k (for example 10).
4. For each candidate, output:
   - rank, score
   - accession number
   - original manager name
   - any available quarter/date column(s) to help disambiguate (optional, do not require)

Decision point: if the top candidates are close in score or look plausibly different entities, do not commit yet. Carry multiple candidates into the next checkpoint.

Checkpoint evidence: a printed ranked candidate list with scores and accession numbers.

### Checkpoint 4: Select and validate the fund match using INFOTABLE.tsv (mandatory)

For each candidate accession number (starting from the best score):
1. Filter INFOTABLE.tsv where accession matches exactly.
2. If holdings_count == 0, reject this candidate and try the next.
3. If multiple candidates yield non-empty holdings, choose the one with:
   - best name match, and
   - plausible quarter/date alignment if such a field is present and relevant to the task inputs.
4. Record the chosen accession number and the evidence (holdings_count).

Hard constraint: do not proceed to downstream fund computations unless holdings_count > 0 in the intended quarter INFOTABLE.tsv.

Checkpoint evidence: chosen ACCESSION_NUMBER with holdings_count > 0 for the same quarter directory.

### Exact search a fund using an accession number (TSV-based)

If you already have an ACCESSION_NUMBER:
1. Filter COVERPAGE.tsv to that exact accession number.
2. If there is no match:
   - Confirm you are using the correct quarter directory.
   - Do not silently switch quarters or files.
3. Also filter INFOTABLE.tsv for that accession number and require holdings_count > 0 before using it.

Checkpoint evidence: coverpage row(s) found for the accession number and non-empty holdings in the same quarter.

### Fuzzy search a stock using its name (CUSIP discovery with holdings validation)

This can be ambiguous (share classes, ADRs, similar names). Prefer holdings-grounded discovery.

Step A: Generate CUSIP candidates from actual holdings (preferred)
1. From the quarter INFOTABLE.tsv, build distinct rows for:
   - CUSIP, and any issuer/name columns if present.
2. If issuer/name columns exist, fuzzy match the stock query against those names to produce a ranked list of CUSIP candidates.
3. If issuer/name columns do not exist, do not fabricate CUSIPs. You must obtain CUSIP candidates from another verified source, then validate them in Step B.

Step B: Validate the chosen CUSIP in holdings (mandatory)
1. Normalize CUSIP to uppercase.
2. Confirm it exists in INFOTABLE.tsv for the intended quarter.
3. If an option flag column exists and the intent is common equity:
   - Filter to rows where the option flag is empty/null (non-option).
   - Require that the non-option filtered row count is > 0.
4. If only option rows exist for the CUSIP and common equity is intended, treat as ambiguous and return to Step A to search for another candidate.

Checkpoint evidence: the chosen (quarter, CUSIP) exists in holdings, and (when required) non-option rows exist.

### Fallbacks and safety constraints (apply throughout)

- Never hard-code repository-relative script paths, file names beyond what you have verified in the quarter directory, or CLI flags. Always discover and validate.
- Never take irreversible actions (overwriting files, deleting data) as part of this skill.
- Do not proceed with a selected ACCESSION_NUMBER or CUSIP unless you have evidence from the quarter INFOTABLE.tsv that it exists (row count > 0).
- When results are ambiguous, prefer returning a short ranked list with evidence (scores and validation counts) rather than committing to an unvalidated single match.
- Always keep CUSIPs uppercase and avoid substituting option positions (PUT/CALL) for common equity intent unless the task explicitly requests options.