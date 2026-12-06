---
name: 13f-analyzer
description: Analyze SEC 13F data to summarize a fund’s holdings, compare holdings across quarters, and find top holders of a security.
---

## Overview

The helper programs are installed under `/skills/13f-analyzer/scripts`. Run them
from that absolute path; the task workspace is normally `/root`, so
`scripts/...` and `/root/scripts/...` are not equivalent paths. If a helper
cannot be found, check `/skills/13f-analyzer/scripts` before writing a replacement
analysis pipeline.

## Quarter-scoped inputs (must verify before trusting outputs)

Cross-quarter analysis is only correct when every invoked helper reads inputs
from the intended quarter directories under `/root/<quarter>/...` (or a provided
`--data_root`), not from fixed global paths like `/root/INFOTABLE.tsv`.

Before using any helper output in an answer:

1. Confirm the helper accepts `--quarter` (and `--baseline_quarter` for
   comparisons) and that those arguments are actually used to construct every
   input path it reads.
2. Print/log the resolved input filenames (or inspect the script) and verify
   they contain the requested quarter(s).
3. Sanity-check quarter alignment: row counts are non-zero and key report-period
   fields (e.g., cover page `REPORTCALENDARORQUARTER`) match the intended
   quarter(s).

Read `references/quarter_scoped_io.md` when a helper’s output depends on which
quarter directory was read (especially cross-quarter “Top Buys/Top Sells” or
“top holders” queries). Skip when the helper only uses caller-provided in-memory
data and does not read from `/root/<quarter>/...`.

### Analyze the holding summary of a particular fund in one quarter:

```bash
python3 /skills/13f-analyzer/scripts/one_fund_analysis.py \
    --accession_number ... \
    --quarter 2025-q2 \
```

This script will print out several basic information of a given fund on 2025-q2, including total number of holdings, AUM, total number of stock holdings, etc.

Interpret the printed fields precisely:

- `Total AUM` is the fund AUM across all reported holdings.
- `Total number of holdings` counts all reported holding rows.
- `Number of stock holdings` counts rows remaining after the helper's stock
  `TITLEOFCLASS` filter. When a question asks how many stocks the fund holds,
  use this field—not total holdings, `TABLEENTRYTOTAL`, or the number of unique
  CUSIPs.


### Analyze the change of holdings of a particular fund in between two quarters:

```bash
python3 /skills/13f-analyzer/scripts/one_fund_analysis.py \
    --quarter 2025-q3 \
    --accession_number <accession number assigned in q3> \
    --baseline_quarter 2025-q2 \
    --baseline_accession_number <accession number assigned in q2>
```

This script will print out the dynamic changes of holdings from 2025-q2 to 2025-q3, such as newly purchased stocks ranked by notional value, and newly sold stocks ranked by notional value.

## VALUE units (state/normalize before “dollar value” ranking)

The 13F `VALUE` field is commonly reported in thousands of dollars. When a task
asks for a “dollar value” change or rankings by value increase, explicitly
state the unit you are using and keep it consistent across both quarters; if
true dollars are required, normalize accordingly before computing deltas.

Read `references/value_units.md` when computing or reporting cross-quarter
“value increase/decrease” amounts or rankings. Skip when the question only
requires share counts or a non-monetary ordering.

### Analyze which funds hold a stock to the most extent

```bash
python3 /skills/13f-analyzer/scripts/holding_analysis.py \
    --cusip <stock cusip> \
    --quarter 2025-q3 \
    --topk 10
```

This script will print out the top 10 hedge funds who hold a particular stock with highest notional value.
