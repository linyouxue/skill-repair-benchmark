---
name: fuzzy-name-search
description: Find 13F funds or securities from approximate names, then validate results against the requested quarter’s filings.
---

## Workflow: quarter-scoped validation for search results

If the caller requests a specific quarter, treat it as a hard constraint: load that quarter’s data (or validate matches against it) before returning a final accession/CUSIP.

Read references/quarter_scoped_paths.md when adding a new search script or when a script claims quarter validation.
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

Read references/equity_filter_integrity.md when the name matches only option positions or filtering returns no candidates.
Skip when the caller explicitly asks for options.
