---
name: 13f-analyzer
description: Analyze SEC 13F quarters to compute holdings, AUM, and quarter-over-quarter changes using helper scripts while preserving their filtering and grouping semantics.
---

## Overview

The helpers define the stock-selection and aggregation semantics for this skill.
Do not silently broaden their stock universe when reproducing their results.

## Quick pre-run audit (do this before trusting any helper output)

1. Confirm every helper that accepts `--quarter` actually reads data from a
   quarter-scoped path (e.g., `<data_root>/<quarter>/INFOTABLE.tsv` and
   `<data_root>/<quarter>/COVERPAGE.tsv`), not an unscoped or legacy location.
2. Confirm any `TITLEOFCLASS` allowlist is syntactically a real Python list of
   strings (no missing commas) and has plausible size.
3. Confirm the helper’s printed fields match the question’s required entity:
   e.g., “top managers” requires `FILINGMANAGER_NAME`, not `ACCESSION_NUMBER`.

Read references/helper-audit-and-joins.md when helper output looks plausible but is missing required semantics (wrong quarter, too-few rows, identifiers without names). Skip when you are not using helper scripts.


### Analyze the holding summary of a particular fund in one quarter:

```bash
python3 scripts/one_fund_analysis.py \
    --accession_number ... \
    --quarter 2025-q2 \
```

This script will print out several basic information of a given fund on 2025-q2, including total number of holdings, AUM, total number of stock holdings, etc.

Interpret the printed fields precisely:

- `Total AUM` is the fund AUM across all reported holdings.
- `Total number of holdings` counts all reported holding rows.
- `Number of stock holdings` counts rows remaining after the helper's stock
  `TITLEOFCLASS` filter.

When a question asks **how many stocks** the fund holds, treat that as a
**distinct-position** metric (typically unique `CUSIP` values) on the same
filtered universe; do **not** answer with a line-item row count unless the
question explicitly asks for “line items/rows”.

```python
# Given a holdings DataFrame already filtered to the intended universe
row_count = len(holdings)
unique_cusips = holdings["CUSIP"].nunique(dropna=True)
answer_how_many_stocks = unique_cusips
```

Read references/stock-count-semantics.md when the prompt uses ambiguous counting language (e.g., “how many stocks/positions/holdings”) or when a helper prints a row-count that could be mistaken for a distinct-stock count. Skip when the question explicitly asks for “rows/line items”.


### Analyze the change of holdings of a particular fund in between two quarters:

```bash
python scripts/one_fund_analysis.py \
    --quarter 2025-q3 \
    --accession_number <accession number assigned in q3> \
    --baseline_quarter 2025-q2 \
    --baseline_accession_number <accession number assigned in q2>
```

This script will print out the dynamic changes of holdings from 2025-q2 to 2025-q3. Such as newly purchased stocks ranked by notional value, and newly sold stocks ranked by notional value.

For a request ranked by dollar-value increase, take the requested number of
CUSIPs from the beginning of the helper's `Top Buys` output, preserving order.
Do not rank by share-count change, percentage change, or an unfiltered
`INFOTABLE`.

If the comparison must be reproduced in custom code, preserve the helper's
pipeline exactly:

1. In each quarter, select the requested accession number and apply the same
   stock `TITLEOFCLASS` filter used by the helper.
2. Group each filtered quarter by `CUSIP` and sum `VALUE`.
3. Outer-join the two quarters and fill missing current/baseline values with 0.
4. Compute `ABS_CHANGE = current VALUE - baseline VALUE`.
5. Keep positive changes and sort `ABS_CHANGE` descending.

Before returning an answer, verify that the requested top-k contains exactly k
unique CUSIP strings in the printed order.


### Analyze which funds hold a stock to the most extent

```bash
python scripts/holding_analysis.py \
    --cusip <stock cusip> \
    --quarter 2025-q3 \
    --topk 10
```

This script will print out the top 10 hedge funds who hold a particular stock with highest notional value.

When the question asks for “fund managers”, ensure the final output includes
manager names (join `ACCESSION_NUMBER` to `FILINGMANAGER_NAME` via
`COVERPAGE.tsv`) rather than returning accession numbers alone.


## Common pitfalls

- Treating a helper’s `--quarter` argument as authoritative without checking
  the actual file paths it reads.
- Using a malformed stock `TITLEOFCLASS` allowlist (e.g., missing commas) that
  silently filters out legitimate equity rows and changes rankings.
- Confusing line-item counts (rows after filters) with distinct-position counts
  (unique `CUSIP`s) when answering “how many stocks”.
- Answering an entity question with the wrong identifier type (accession
  numbers instead of manager names).
