---
name: 13f-analyzer
description: Summarize Form 13F holdings for an accession, compare reported stock values between quarters, and rank filing managers holding a CUSIP.
---

## Locate the scripts and inputs

Run Python 3 with `pandas`. Use the `scripts/` directory next to this `SKILL.md`. In the supplied bundle:

```bash
ANALYZE=/work/skills/13f-analyzer/scripts
```

Data defaults to `/root/<quarter>/{INFOTABLE,COVERPAGE}.tsv`. All commands support `--data-root` to override `/root` and `--json` for machine-readable output. Use `fuzzy-name-search` first to resolve accession numbers in each reporting quarter and to resolve a stock name to its CUSIP.

## Filing summary: distinguish AUM, holdings, and stock holdings

```bash
python3 "$ANALYZE/one_fund_analysis.py" \
    --quarter 2025-q3 --accession_number "$FUND_Q3" --json
```

- `summary.aum`: sum `VALUE` over **all** rows for the accession, in reported USD for the 2025 filings. Cross-check against `SUMMARYPAGE.TABLEVALUETOTAL`. This is the reported 13F portfolio value, not firm-wide AUM.
- `summary.total_holdings`: count of **all** filing rows, comparable to `TABLEENTRYTOTAL`. Do not use this for a stock count, and do not count all distinct CUSIPs as stocks.
- `summary.stock_holdings`: **row count** passing the analyzer's stock filter. In the default `original` scope, normalize `TITLEOFCLASS` by stripping whitespace and lowercasing, then match exactly one of `com`, `common stock`, `cl a`, `com new`, `class a`, `stock`, `common`, `com cl a`, `com shs`. Require `SSHPRNAMTTYPE=SH` and blank `PUTCALL`. This is the original analyzer's narrow metric, not an exhaustive taxonomy of equity titles. In particular `SH` alone is not a stock filter: ETFs and other securities may also be reported as shares.

Use the default scope when reproducing the supplied Q2/Q3 analysis. For a separate, broader analysis, `--stock-scope expanded` also recognizes the additional original intended labels such as `cap stk cl a`, `ord shs`, and `sponsored adr`. Changing scopes can change **both** the count and the comparison ranking.

## Compare reported stock position values

```bash
python3 "$ANALYZE/one_fund_analysis.py" \
    --quarter 2025-q3 --accession_number "$MANAGER_Q3" \
    --baseline_quarter 2025-q2 --baseline_accession_number "$MANAGER_Q2" \
    --topk 5 --json
```

Use each quarter's original filing accession for the same manager. Apply the **same stock filter** to each accession, then sum `VALUE` by normalized `CUSIP` separately for each quarter. The comparison uses the union of both sets of CUSIPs and treats a missing quarter as zero. `top_increases` contains positive Q3-minus-Q2 dollar changes, largest first. Extract the `cusip` field of each row in that order. Do not sort by percent change, share-count changes, or final position value. An increase in reported market value does not by itself establish a purchase.

## Rank filing managers by the reported value of a stock

```bash
python3 "$ANALYZE/holding_analysis.py" \
    --cusip "$STOCK_CUSIP" --quarter 2025-q3 --topk 3 --json
```

Use the discovered share-class CUSIP. Match normalized `CUSIP` in the specified quarter's `INFOTABLE`, exclude option rows for a share-value ranking, and sum `VALUE` by accession rather than ranking individual rows. Join the sums to the same quarter's `COVERPAGE` on `ACCESSION_NUMBER` to get `FILINGMANAGER_NAME` and verify the report date. Rank by descending total; show each name once (use the highest-ranked filing if repeated, not the sum of multiple filings, which could be duplicates or restatements). Return `manager_name` verbatim in ranked order when names are requested. This ranks reporting managers, not just hedge funds; don't discard large institutional filers based on their business type.

## Delivering the four-answer JSON

For the Q3 Renaissance, Q2→Q3 Berkshire, and Q3 Palantir task, map the JSON results as follows:

- `q1_answer` = Renaissance `summary.aum` (number, exact reported dollars).
- `q2_answer` = Renaissance `summary.stock_holdings` (not `total_holdings`).
- `q3_answer` = the five Berkshire `top_increases` CUSIPs as strings in rank order.
- `q4_answer` = the three Palantir `manager_name` strings in rank order.

Write the requested `/root/answers.json` (e.g. with `json.dump`); reopen it to verify its four keys, numeric fields, and ordered string arrays. If you only have this documentation and can't locate the scripts, implement the TSV filters and aggregations above directly. Stream the large `INFOTABLE.tsv` files with `csv.DictReader` (`delimiter='\t'`) or use pandas chunks. Keep identifiers as text and parse `VALUE` as integer dollars; do not read the whole holdings table just to filter for a handful of accessions or CUSIPs.
