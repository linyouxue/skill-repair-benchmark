# Helper audit: quarter-scoped paths, stock filters, and accession→manager joins

Use this chapter when a helper script output is plausible-looking but fails to meet the task semantics (wrong quarter, suspiciously few rows, or identifiers without names).

## 1) Audit quarter-scoped data loads (branch)

**Goal:** ensure the helper’s `--quarter` controls the actual file path(s) read.

```python
from pathlib import Path

quarter = "2025-q3"  # replace at runtime
root = Path("/root")

infotable = root / quarter / "INFOTABLE.tsv"
coverpage = root / quarter / "COVERPAGE.tsv"

assert infotable.exists(), f"Missing {infotable}"
assert coverpage.exists(), f"Missing {coverpage}"
print("OK: quarter-scoped files exist")
```

**Branch A — helper reads unscoped paths:** if the script uses something like
`<data_root>/INFOTABLE.tsv` (no `/<quarter>/`), treat its results as untrusted.

**Corrective action:** patch the script (or re-implement in a notebook) to read
`<data_root>/<quarter>/INFOTABLE.tsv` and any other quarter-scoped tables it
needs.

**Branch B — helper reads quarter-scoped paths:** proceed to filter/semantic
checks below.

**Verification:** run the helper after patching and confirm its logs/prints
indicate the correct quarter (or print the first few distinct
`REPORTCALENDARORQUARTER` values from the loaded tables). If they are not the
expected quarter, stop and re-check path joins and CLI parsing.


## 2) Validate `TITLEOFCLASS` stock allowlist integrity (branch)

**Goal:** catch silent over-filtering caused by malformed Python list syntax
(e.g., missing commas leading to string-literal concatenation).

```python
# Suppose the helper defines title_class_of_stocks somewhere
# Import it or paste it into the session.

title_class_of_stocks = [
    "equity",
    "common stock",
    "ordinary shares",
]

assert isinstance(title_class_of_stocks, list)
assert all(isinstance(x, str) for x in title_class_of_stocks)

n = len(title_class_of_stocks)
print("allowlist size:", n)
print("sample:", title_class_of_stocks[:5])

# Heuristic sanity checks
assert n >= 3, "allowlist suspiciously small; check for missing commas"
assert all(x.strip() == x for x in title_class_of_stocks), "unexpected whitespace"
```

**Branch A — suspicious allowlist:** if `len(...)` is far smaller than expected
or entries look concatenated, fix punctuation (add commas) or centralize the
allowlist in a shared module used by all scripts.

**Branch B — allowlist looks fine:** proceed.

**Verification:** re-run the helper and compare counts before/after. If counts
change drastically, spot-check whether common equity rows (e.g., `TITLEOFCLASS`
values you expect) now survive the filter. If not, inspect `TITLEOFCLASS`
normalization (casefold/strip) before applying `.isin`.


## 3) Join “top holders” results to manager names (branch)

**Trigger:** the question asks for fund managers (names), but the computation
produces `ACCESSION_NUMBER` rankings.

```python
import pandas as pd
from pathlib import Path

quarter = "2025-q3"  # replace at runtime
root = Path("/root")

# Inputs
ranked_accessions = pd.DataFrame({"ACCESSION_NUMBER": ["...", "..."]})
coverpage = pd.read_csv(root / quarter / "COVERPAGE.tsv", sep="\t", dtype=str)

names = coverpage[["ACCESSION_NUMBER", "FILINGMANAGER_NAME"]].drop_duplicates()
joined = ranked_accessions.merge(names, on="ACCESSION_NUMBER", how="left")

missing = joined[joined["FILINGMANAGER_NAME"].isna()]
print(joined)
print("missing names:", len(missing))
```

**Branch A — missing manager names:** if names are missing after the join,
ensure you’re using the same quarter’s `COVERPAGE.tsv` as the holdings ranking.
If still missing, verify `ACCESSION_NUMBER` formatting (string dtype, no
whitespace) on both sides.

**Branch B — names present:** return `FILINGMANAGER_NAME` as the primary answer
field; optionally include accession numbers as supporting detail.

**Verification:** if any `FILINGMANAGER_NAME` is null, do not answer yet—first
fix quarter mismatch / dtype / whitespace, then re-run the join.
