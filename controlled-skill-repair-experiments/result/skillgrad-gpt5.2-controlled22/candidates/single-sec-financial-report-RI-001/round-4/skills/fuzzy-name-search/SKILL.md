---
name: fuzzy-name-search
description: Search SEC 13F fund and stock metadata by fuzzy keywords while validating quarter scope, identifiers, and equity-vs-derivative semantics.
---

## Overview

This tool is a search step that should immediately unlock downstream computations.
Avoid spending time looking for alternative helpers once you can retrieve the needed identifiers.

## Execution gate

- If you cannot locate/run a search helper quickly, pivot to directly loading the quarter’s `COVERPAGE`/issuer tables and implementing a simple fuzzy match in custom code; do not stall on environment exploration.


## Quick pre-run audit (when search results will drive downstream analysis)

1. Ensure the script is run against (or verified against) the requested quarter
   dataset; do not assume a default quarter.
2. If you will treat a returned CUSIP as “the stock”, confirm it appears in the
   requested quarter’s `INFOTABLE` after the common-equity (non-option) filter.

Read references/helper-audit-and-joins.md when a search helper’s quarter scope or equity/option semantics are unclear. Skip when you only need approximate spelling and will still validate against the quarter’s tables.

## Usage

### Fuzzy search a fund using its name

```bash
python3 scripts/search_fund.py --keywords "..." --quarter ... --topk ...
```

Normalize whitespace and case when reviewing matches. Verify the returned
manager name and prefer a non-amendment filing. Accession numbers are filing
identifiers, so search and validate them independently for every quarter; never
reuse one quarter's accession number for another quarter.


### Exact search a fund using accession number

```bash
python3 scripts/search_fund.py --accession_number ... --quarter ...
```


### Fuzzy search a stock using its name

```bash
python3 scripts/search_stock_cusip.py --keywords ... --topk ...
```

Normalize CUSIPs to uppercase and confirm the selected CUSIP occurs in the
requested quarter's `INFOTABLE`. If a name maps to common equity and option
positions, a request for the stock means the non-option common-equity CUSIP;
do not substitute a Call or Put position.


## Common pitfalls

- Stalling on script discovery instead of pivoting to direct table inspection and completing the pipeline.
- Treating a search helper as quarter-agnostic and reusing a CUSIP/accession
  without validating it in the requested quarter.
- Treating “the stock” as including option positions; default to common equity
  unless the question explicitly asks for derivatives.
