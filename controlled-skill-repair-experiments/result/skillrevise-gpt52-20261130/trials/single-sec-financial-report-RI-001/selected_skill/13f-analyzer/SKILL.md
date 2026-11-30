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
   - If the task provides explicit quarter folders, use those exact paths.
   - Check both quarter directories exist and are readable.
   - Do not copy, move, or rename the data directories.

2. Discover helper script locations (no hard-coded relative paths):
   - Define SKILL_DIR as the directory containing this SKILL.md.
   - Search for required helpers by scanning:
     - SKILL_DIR
     - A small number of parent directories above SKILL_DIR
     - The current workspace root (discover by printing current directory and listing)
   - Required helper capabilities (filenames may vary; match by functionality first):
     - Fund summary / AUM / holdings count per accession (commonly one_fund_analysis.py)
     - Cross-quarter change for one fund (may be same script as above)
     - Stock-centric top holders by CUSIP (commonly holding_analysis.py)
     - Fuzzy search COVERPAGE for manager name to accession_number (commonly in fuzzy-name-search)
   - Record resolved absolute paths for each helper you plan to use.
   - Fail fast if you cannot locate a helper for any required capability.

3. Verify the helpers run before using their outputs:
   - For each discovered helper script, run with --help (preferred) or a minimal
     no-write invocation that does not modify data.
   - Proceed only if each helper exits successfully (exit code 0).
   - If a helper requires arguments even for --help, inspect the file header or
     usage text and provide the minimal required args safely.

Bounded fallback if helpers are missing or cannot run:
- Do not proceed with ad-hoc analysis that invents a stock filter or changes
  aggregation semantics.
- Only proceed with a manual pipeline if BOTH are true:
  (a) you can locate and read the helper source code that defines the stock
      selection (for example, TITLEOFCLASS filter), and
  (b) you can exactly replicate that filter and aggregation steps.
- Otherwise, stop and report which helper capability is missing/unrunnable.

### Obtain an accession number for a manager in a given quarter (required for all questions)

Procedure:
1. Use the COVERPAGE fuzzy-search helper for the quarter being analyzed.
2. Search using the task-provided manager name string (case-insensitive).
3. Select the best match from the helper output and record its accession_number.
4. Repeat this independently per quarter; do not reuse an accession_number across quarters.

Checkpoint:
- If multiple close matches exist (ambiguous), do not guess. Tighten the search
  term (add/removes words) or inspect the candidate list for exact manager identity.

### Analyze the holding summary of a particular fund in one quarter

Procedure:
1. Ensure preflight completed and you have a runnable fund-summary helper.
2. Run the helper for the requested quarter and accession_number:
   - Use the quarter identifier and data root arguments expected by the helper
     (discover exact flags via --help).
   - Pass the explicit quarter folder path when the helper supports it.

Checkpoint: interpret printed fields precisely:
- "Total AUM" is the fund AUM across all reported holdings.
- "Total number of holdings" counts all reported holding rows.
- "Number of stock holdings" counts rows remaining after the helper's stock
  filter (often based on TITLEOFCLASS). When a question asks how many stocks
  the fund holds, use this field (not total holdings, TABLEENTRYTOTAL, or unique CUSIPs).

If the helper output does not contain these fields (or names differ), do not
guess. Re-run with --help, inspect the script output contract, or stop.

### Analyze the change of holdings between two quarters for one fund

Procedure:
1. Ensure preflight completed and you have a runnable quarter-compare capability.
2. Obtain the accession_number for each quarter independently using the COVERPAGE
   fuzzy-search procedure above.
3. Run the helper comparison mode using current and baseline quarters and their
   accession_numbers (discover flag names via --help).

Checkpoint: for a request ranked by dollar-value increase:
- Take the requested number of CUSIP strings from the beginning of the helper's
  "Top Buys" (or equivalent) output, preserving the printed order.
- Do not rank by share-count change, percentage change, or an unfiltered table.

If you must reproduce the comparison in custom code (only after confirming the
helper stock filter logic from source), preserve the helper pipeline exactly:
1. In each quarter, select the requested accession_number and apply the same
   stock filter used by the helper.
2. Group each filtered quarter by CUSIP and sum VALUE.
3. Outer-join the two quarters and fill missing current/baseline values with 0.
4. Compute ABS_CHANGE = current VALUE - baseline VALUE.
5. Keep positive changes and sort ABS_CHANGE descending.

Before returning an answer, verify that the requested top-k contains exactly k
unique CUSIP strings in the printed order.

### Analyze which funds hold a stock the most (top holders for a CUSIP)

Procedure:
1. Ensure preflight completed and you have a runnable stock-holder ranking helper.
2. Obtain the stock CUSIP using an environment-supported lookup:
   - Prefer a provided helper or dataset table that maps issuer/ticker/name to CUSIP.
   - If multiple candidates exist, disambiguate using the issuer name.
3. Run the helper for the requested quarter, CUSIP, and topk (discover flags via --help).

Checkpoint:
- Use the printed ranking as-is (highest notional value first), unless the task
  explicitly requests a different metric.
- If the helper output is ambiguous about value units, do not infer; inspect
  helper documentation/source.

### Output safety (when the task requires writing files)

If the task requires writing a result artifact to an exact path (for example, /root/answers.json):
1. Write only to the task-specified path. Do not write to a different directory.
2. Immediately verify existence and readability at that exact path:
   - Check file exists and is non-empty.
   - Load/parse and validate against the required schema:
     - Required keys present
     - Types match (numbers vs strings vs arrays)
     - Required array lengths match the task (for example, top-5 or top-3)
3. Do not claim completion if any check fails; fix the write or schema mismatch and re-verify.