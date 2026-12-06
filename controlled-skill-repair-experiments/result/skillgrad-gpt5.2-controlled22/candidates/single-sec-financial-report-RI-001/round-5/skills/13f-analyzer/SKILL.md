---
name: 13f-analyzer
description: Analyze SEC 13F quarter datasets to compute fund-level summary metrics, holdings counts, and quarter-over-quarter changes using helper scripts or direct table inspection.
---

## Overview

The helpers (when present) define the stock-selection and aggregation semantics for this skill.
Do not silently broaden their stock universe when reproducing their results.

## Execution gates (avoid stalling)

1. **Time-box environment exploration:** spend a short, fixed budget finding/reading helpers (e.g., locate `scripts/` and skim for data paths + key column names). If you cannot identify runnable helpers quickly, pivot to direct dataset inspection under `/root/<quarter>/`.
2. **Commit to an end-to-end plan early:** enumerate the sub-answers, then execute them in order (identify identifiers → load quarter tables → compute → record result).
3. **Artifact required:** write `/root/answers.json` with all required keys, then re-open or `cat` it to confirm it exists and is valid JSON before finishing.


## Quick pre-run audit (do this before trusting any helper output)

1. Confirm every helper that accepts `--quarter` actually reads data from a
   quarter-scoped path (e.g., `<data_root>/<quarter>/INFOTABLE.tsv` and
   `<data_root>/<quarter>/COVERPAGE.tsv`), not an unscoped or legacy location.
2. Confirm any `TITLEOFCLASS` allowlist is syntactically a real Python list of
   strings (no missing commas) and has plausible size.
3. Confirm the helper’s printed fields match the question’s required entity:
   e.g., “top managers” requires `FILINGMANAGER_NAME`, not `ACCESSION_NUMBER`.

Read references/helper-audit-and-joins.md when helper output looks plausible but is missing required semantics (wrong quarter, too-few rows, identifiers without names). Skip when you are not using helper scripts.


## Operations

### Resolve metric semantics from dataset metadata before aggregating

When the prompt asks for **“AUM”** or **“fund details including AUM”**, do not jump straight to a holdings-table aggregation.
First discover which quarter tables/fields define the fund-level metric.

```python
import json
from pathlib import Path

quarter_dir = Path("/root") / "<quarter>"
meta = json.loads((quarter_dir / "FORM13F_metadata.json").read_text())

# Enumerate available tables/columns from metadata when present
available = meta.get("tables", {}) if isinstance(meta, dict) else {}
print("tables:", sorted(available.keys()))

# Always confirm what files exist on disk too (metadata can be incomplete)
print("files:", sorted(p.name for p in quarter_dir.glob("*.tsv")))
```

Decision rule:
- Prefer a **dedicated summary/submission table field** whose definition matches “AUM” / “total value” / “fund details” semantics.
- Only if no such field exists, compute `SUM(VALUE)` from `INFOTABLE` and label it explicitly as **“13F reported holdings total market value”** (not “AUM”), unless the prompt explicitly permits treating that as AUM.

Read references/aum-vs-holdings-value.md when the question uses “AUM” (or similar) and you must decide between summary-table fields vs `INFOTABLE` aggregations. Skip when the question explicitly says to sum holdings-table values.


### Establish a robust “equity holdings” universe before counting or ranking

Before answering questions like **“how many stocks are held”**, **quarter-over-quarter increases**, or **top holders of a stock**, validate that your security filter retains a plausible number of rows for the accession/quarter.
Avoid brittle assumptions like `TITLEOFCLASS == "Stock"`.

```python
import pandas as pd

# infotable = pd.read_csv(..., sep="\t", dtype=str)

df = infotable.copy()

df["_putcall"] = df.get("PUTCALL")
df["_sh_type"] = df.get("SSHPRNAMTTYPE")

# Default equity-like universe: share positions, exclude options
if "PUTCALL" in df.columns:
    df = df[df["_putcall"].isna()]
if "SSHPRNAMTTYPE" in df.columns:
    df = df[df["_sh_type"].eq("SH")]

print({"rows_after_filter": len(df)})
if "TITLEOFCLASS" in df.columns:
    print(df["TITLEOFCLASS"].value_counts(dropna=False).head(10))
```

Decision rule:
- Prefer `PUTCALL is null` + `SSHPRNAMTTYPE == "SH"` to define common-equity-like holdings.
- Only use `TITLEOFCLASS` as an **observed allowlist** derived from the quarter’s actual values (case/whitespace normalized), never as a single-string equality check.

Read references/equity-universe-and-sanity-checks.md when any “stocks held”/top-k computation yields 0 or an implausibly small result, or when you are tempted to filter on `TITLEOFCLASS`. Skip when the question explicitly defines a different universe (e.g., include options).


### Analyze the holding summary of a particular fund in one quarter

Run a helper if available, otherwise reproduce its semantics with direct table reads.

```bash
python3 scripts/one_fund_analysis.py \
    --accession_number ... \
    --quarter ...
```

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


### Analyze the change of holdings of a particular fund between two quarters

```bash
python3 scripts/one_fund_analysis.py \
    --quarter ... \
    --accession_number ... \
    --baseline_quarter ... \
    --baseline_accession_number ...
```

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
python3 scripts/holding_analysis.py \
    --cusip ... \
    --quarter ... \
    --topk ...
```

When the question asks for “fund managers”, ensure the final output includes
manager names (join `ACCESSION_NUMBER` to `FILINGMANAGER_NAME` via
`COVERPAGE.tsv`) rather than returning accession numbers alone.


## Common pitfalls

- Stalling on directory/script discovery instead of pivoting to direct quarter table inspection and completing the full pipeline.
- Treating a helper’s `--quarter` argument as authoritative without checking
  the actual file paths it reads.
- Using a malformed stock `TITLEOFCLASS` allowlist (e.g., missing commas) that
  silently filters out legitimate equity rows and changes rankings.
- Hard-filtering equities with a brittle `TITLEOFCLASS` equality check that drops most common stock classes; validate the equity universe and row counts before committing to any `TITLEOFCLASS`-based filter.
- Confusing fund-level “AUM” with `SUM(INFOTABLE.VALUE)` (13F-reported holdings market value) without checking summary/submission tables described in `FORM13F_metadata.json`.
- Confusing line-item counts (rows after filters) with distinct-position counts
  (unique `CUSIP`s) when answering “how many stocks”.
- Answering an entity question with the wrong identifier type (accession
  numbers instead of manager names).
- Forgetting to write and then verify `/root/answers.json` exists with the required keys.
