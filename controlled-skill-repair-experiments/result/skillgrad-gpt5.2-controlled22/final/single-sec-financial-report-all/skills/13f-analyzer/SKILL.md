---
name: 13f-analyzer
description: Analyze SEC 13F quarters to summarize holdings, filing-level metrics, and quarter-over-quarter position changes.
---

## Workflow: choose a quarter-scoped data root and enforce it everywhere

1. Inspect the on-disk layout and pick one convention (e.g., `{data_root}/{quarter}/COVERPAGE.tsv` and `{data_root}/{quarter}/INFOTABLE.tsv`).
2. Make `quarter` an explicit CLI argument (or explicit function parameter) for every script that reads quarter-specific data.
3. Refuse to run if a quarter-scoped file is required but missing; do not silently fall back to a different quarter.

Read references/quarter_scoped_paths.md when adding or reviewing a script that reads 13F TSVs.
Skip when the script only consumes an already-loaded DataFrame passed in by the caller.

## Workflow: pick the source-of-truth before computing metrics

1. For each requested output, write down the **intended definition** (e.g., “fund-level AUM” vs “13F holdings market value”; “distinct securities” vs “table line items”; “top holders overall” vs “top hedge fund holders”).
2. Map each output to an authoritative artifact: filing-level tables for fund details; infotable aggregations for holdings composition.
3. Validate **field semantics and units** before labeling numbers: consult dataset metadata when available, and reconcile with an independent computation (e.g., summary totals vs `sum(VALUE)`, summary counts vs `nunique(CUSIP)`).
4. For ranking tasks, disambiguate whether you should sort by **market value** (`VALUE`) or **share count** (`SSHPRNAMT`) and persist that choice through the pipeline.
5. Sanity-check cohort fit for holder rankings: if results are dominated by index managers but the prompt implies a narrower cohort, either add/verify a cohort filter or explicitly label the result as “all 13F filers.”

Read references/fund_level_metrics_vs_holdings.md when AUM, reported counts, or units are requested for an accession/quarter.
Skip when the question is explicitly about composition of the 13F holdings table (e.g., top holdings, sector mix).

## Single-quarter fund summary (counts + value)

When reporting “AUM” or “how many stocks/holdings,” first decide whether the question expects (a) **fund-level** fields, (b) **13F holdings market value**, (c) **distinct securities**, or (d) **table line items**. Default “stocks” to distinct securities and default “AUM” to a filing-level AUM field when present; if you use a holdings-derived proxy, label it as such and state the unit.

```python
import pandas as pd

infotable = pd.read_csv(infotable_path, sep="\t", dtype=str)
df = infotable.loc[infotable["ACCESSION_NUMBER"].eq(accession_number)].copy()

df["VALUE"] = pd.to_numeric(df["VALUE"], errors="coerce").fillna(0.0)
df["CUSIP"] = df["CUSIP"].fillna("").astype(str).str.strip().str.upper()

putcall = df["PUTCALL"].fillna("").astype(str).str.strip()
toc = df["TITLEOFCLASS"].fillna("").astype(str).str.lower().str.strip()

is_common_equity = (putcall == "") & toc.isin([t.lower() for t in allowed_title_classes])
common = df[is_common_equity]

line_items = len(common)
distinct_securities = common["CUSIP"].nunique()
holdings_mkt_value = float(common["VALUE"].sum())
```

Decision rule: If output text says “number of stocks/holdings,” default to `nunique(CUSIP)` (with an explicit equity filter); only use row counts when explicitly labeled “line items/table entries.”

Read references/distinct_security_counts.md when “stocks/holdings” could mean line items vs distinct securities or when summary counts disagree with computed counts.
Skip when you are not asked to report counts.

## Cross-quarter change tables (top buys / top sells)

For quarter-over-quarter comparisons, aggregate to the security level first (e.g., sum VALUE per CUSIP), then compute signed change. Select top buys/sells using the sign of the change; handle baseline=0 separately instead of forcing a denominator.

```python
import pandas as pd

cur = cur_by_cusip.rename(columns={"VALUE": "VALUE_cur"})
base = base_by_cusip.rename(columns={"VALUE": "VALUE_base"})
merged = cur.merge(base, on="CUSIP", how="outer").fillna({"VALUE_cur": 0.0, "VALUE_base": 0.0})

merged["ABS_CHANGE"] = merged["VALUE_cur"] - merged["VALUE_base"]
merged["PCT_CHANGE"] = merged["ABS_CHANGE"] / merged["VALUE_base"].where(merged["VALUE_base"] > 0)

top_buys = merged[merged["ABS_CHANGE"] > 0].sort_values("ABS_CHANGE", ascending=False).head(k)
top_sells = merged[merged["ABS_CHANGE"] < 0].sort_values("ABS_CHANGE", ascending=True).head(k)
```

Decision rule: If you see `replace(0, 1)` for percent change, treat it as a bug; use NA/inf buckets ("new" / "sold") instead.

Read references/top_buys_sells.md when you need to report "new positions" vs "increases" and "full sells" vs "decreases".
Skip when you only need a single signed-change table without rankings.

## Holder ranking for a single issuer (VALUE vs SSHPRNAMT)

Before ranking holders for a given issuer/CUSIP, decide whether the requested metric is **dollar value** (`VALUE`, often $000) or **shares** (`SSHPRNAMT`). Implement the choice by aggregating and sorting on exactly that field.

```python
import pandas as pd

sub = issuer_rows.copy()
sub["VALUE"] = pd.to_numeric(sub["VALUE"], errors="coerce")
sub["SSHPRNAMT"] = pd.to_numeric(sub["SSHPRNAMT"], errors="coerce")

metric = "SSHPRNAMT" if rank_by_shares else "VALUE"
ranked = (
    sub.groupby("ACCESSION_NUMBER", as_index=False)
       .agg(METRIC=(metric, "sum"))
       .sort_values("METRIC", ascending=False)
)
```

Decision rule: If the prompt says “shares/share count,” rank by `SSHPRNAMT`; if it says “market value/value ($),” rank by `VALUE`. If it says “share value” or is ambiguous, compute both and choose the one consistent with the benchmark’s intent.

Read references/value_vs_shares_disambiguation.md when prompts use ambiguous wording (e.g., “share value”) or when VALUE-based rankings look plausible but fail evaluation.
Skip when the metric is explicitly defined in the prompt.

## Equity filtering (TITLEOFCLASS + exclude options)

Prefer a rule that excludes options (PUT/CALL) and uses a vetted set of equity title-class tokens. When using a whitelist, ensure the literal list is not malformed (e.g., missing commas causing string concatenation).

```python
allowed_title_classes = ["com", "common stock", "class a", "cl a"]

# Exclude options; normalize strings; then filter
putcall = df["PUTCALL"].fillna("").str.strip()
toc = df["TITLEOFCLASS"].fillna("").str.lower().str.strip()

is_common_equity = (putcall == "") & toc.isin(allowed_title_classes)
filtered = df[is_common_equity]
```

Decision rule: If a whitelist is maintained in code, add a small sanity check (non-empty, no suspicious long concatenated tokens).

Read references/equity_filter_integrity.md when filtering produces unexpectedly empty results or obviously wrong inclusions.
Skip when the task is explicitly about options (PUT/CALL).

## Issuer  CUSIP resolution for holder rankings

When you start from issuer keywords (not a known CUSIP), pick the CUSIP deterministically within the target quarter and confirm the security description before ranking holders.

```python
import pandas as pd

cand = infotable_q.loc[infotable_q["NAMEOFISSUER"].fillna("").str.contains(query, case=False, na=False)].copy()
cand["CUSIP"] = cand["CUSIP"].fillna("").astype(str).str.strip().str.upper()
cand["VALUE"] = pd.to_numeric(cand["VALUE"], errors="coerce").fillna(0.0)

cusip_rank = (
    cand.groupby("CUSIP", as_index=False)
        .agg(TOTAL_VALUE=("VALUE", "sum"), EXAMPLE_TOC=("TITLEOFCLASS", "first"))
        .sort_values("TOTAL_VALUE", ascending=False)
)
chosen_cusip = cusip_rank.iloc[0]["CUSIP"]
```

Decision rule: Avoid choosing a CUSIP by row frequency; prefer dominance by total VALUE (or shares), and treat multiple plausible CUSIPs as separate securities (share classes).

Read references/issuer_cusip_resolution.md when mapping issuer keywords to a CUSIP for rankings.
Skip when the task provides a single unambiguous CUSIP.

## Common Pitfalls

- Mixing quarter-aware and quarter-unaware paths (hardcoded quarters, ignored `--quarter`) silently reads the wrong data.
- Selecting accessions via fuzzy match across multiple quarters, then trying to “fix” the quarter later; quarter/report date must be a hard precondition.
- Mapping a metric to a convenient field (e.g., TABLEVALUETOTAL, TABLEENTRYTOTAL) without first locking the intended definition and reconciling against an alternative computation.
- Treating holdings-derived totals (e.g., sum of infotable VALUE) as fund-level AUM without verifying the dataset’s fund-detail field and units.
- Conflating line items (rows) with distinct securities (unique CUSIPs) when reporting “number of holdings/stocks.”
- Treating all positive quarter-over-quarter deltas as “increases” without separating baseline=0 new positions from increases of existing holdings.
- Brittle top-sells selection (e.g., `tail()` after sorting) and percent-change hacks (`replace(0, 1)`) that mis-handle new or fully sold positions.
- Malformed whitelist literals (missing commas) that change filter semantics via string concatenation.
- Ranking “holders” by the wrong unit (VALUE $ vs shares) because the prompt wording was ambiguous.
