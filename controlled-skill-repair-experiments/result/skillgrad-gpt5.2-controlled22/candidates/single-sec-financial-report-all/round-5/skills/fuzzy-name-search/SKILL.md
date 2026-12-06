---
name: fuzzy-name-search
description: Find 13F funds or securities from approximate names, then validate results against the requested quarter’s filings.
---

## Workflow: quarter-scoped validation for search results

If the caller requests a specific quarter, treat it as a hard constraint: **filter to that quarter before fuzzy matching**, and assert that every returned accession/CUSIP is present in that quarter’s TSVs.

```python
import pandas as pd

# 1) Hard filter to the requested quarter first (then score)
scoped = coverpage.loc[coverpage["REPORTCALENDARORQUARTER"].eq(target_report_date)].copy()
scoped["SCORE"] = scoped["FILINGMANAGER_NAME"].fillna("").map(score_fn)

# 2) Deterministically choose among in-quarter candidates
chosen = scoped.sort_values(["SCORE"], ascending=False).head(1).iloc[0]
accession_number = chosen["ACCESSION_NUMBER"]

# 3) Guardrail: refuse to proceed if quarter doesn’t match
assert chosen["REPORTCALENDARORQUARTER"] == target_report_date
```

Decision rule: If filtering to the quarter leaves multiple near-ties (amendments, similar manager entities), add a deterministic tie-breaker using an in-quarter filing metric (e.g., a summary total) rather than relaxing the quarter constraint.

Read references/quarter_scoped_accession_selection.md when choosing an accession by fuzzy name match for a quarter-specific task.
Skip when the query is explicitly "across all quarters" and output is labeled as such.

## Usage

### Fuzzy search a fund using its name

```bash
python3 scripts/search_fund.py --keywords "bridgewater" --quarter 2025-q2 --topk 10
```

### Exact search a fund using accession number

```bash
python3 scripts/search_fund.py \
    --accession_number ... \
    --quarter 2025-q2
```

### Fuzzy search a stock using its name (return common equity CUSIPs)

Normalize CUSIPs to uppercase and return the non-option common-equity security (exclude rows with non-empty PUTCALL). If a quarter is provided, confirm the selected CUSIP appears in that quarter’s `INFOTABLE.tsv`.

```bash
python3 scripts/search_stock_cusip.py --keywords "..." --quarter 2025-q2 --topk 10
```

Read references/issuer_cusip_resolution.md when issuer keywords match multiple plausible CUSIPs or when selecting a single CUSIP for holder rankings.
Skip when the caller provides an exact CUSIP or an external mapping table.

Read references/equity_filter_integrity.md when the name matches only option positions or filtering returns no candidates.
Skip when the caller explicitly asks for options.
