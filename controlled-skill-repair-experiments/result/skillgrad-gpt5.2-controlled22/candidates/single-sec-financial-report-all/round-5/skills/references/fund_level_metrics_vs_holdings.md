# Fund-level metrics vs holdings-derived metrics (13F TSV bundles)

Use this when the question asks for **fund details** (e.g., “including AUM”) or when “# stocks held” appears to be benchmarked to filing summary fields.

## Goal

Produce answers that match the dataset’s *defined* filing-level fields (AUM, reported number of holdings, etc.) rather than convenient recomputations from the holdings infotable.

## Procedure (branched)

### 1) Locate candidate fund-detail sources for the accession/quarter

Typical candidates include TSVs like `COVERPAGE.tsv`, `SUMMARYPAGE.tsv`, or a dedicated `FUND_DETAILS.tsv` (names vary by bundle). Start by scanning for files that (a) are keyed by accession number and (b) have a small number of rows per filing.

```python
from pathlib import Path
import pandas as pd

quarter_dir = Path(data_root) / quarter
candidates = [p for p in quarter_dir.glob("*.tsv") if "INFO" not in p.name.upper()]

hits = []
for p in candidates:
    df = pd.read_csv(p, sep="\t", dtype=str, nrows=5)
    cols = [c.lower() for c in df.columns]
    if any("accession" in c for c in cols):
        hits.append((p.name, df.columns.tolist()))

hits
```

**Branch:**
- If you find a table that clearly contains AUM (e.g., column contains `aum`, `assets under management`, `total assets`), go to step 2.
- If no table contains an AUM-like field, go to step 3 (proxy path).

### 2) Extract the filing-level field(s) and check units/semantics

```python
import pandas as pd

details = pd.read_csv(details_path, sep="\t", dtype=str)
row = details.loc[details["ACCESSION_NUMBER"].eq(accession_number)].iloc[0]

raw = row[aum_column]
aum_value = float(str(raw).replace(",", "").strip())

# lightweight unit cue check
unit_hint = " ".join(map(str, details.columns)).lower()
unit_is_thousands = ("$000" in unit_hint) or ("thousand" in unit_hint)

(aum_value, unit_is_thousands)
```

**Branch:**
- If the unit appears to be in thousands, scale (or keep) *only* if the benchmark expects that unit; otherwise, convert and label the unit explicitly in your output.
- If the extracted field’s label/column name does not clearly indicate AUM, do not use it; return to step 1 and find a better candidate.

### 3) Proxy path: compute holdings market value (only when allowed)

Compute a holdings-derived total **only** when either (a) the task explicitly defines “AUM” as the sum of the holdings VALUE field, or (b) you cannot find any fund-detail AUM field and you clearly label the metric as a proxy (e.g., “13F holdings market value”).

```python
import pandas as pd

df = pd.read_csv(infotable_path, sep="\t", dtype=str)
df = df[df["ACCESSION_NUMBER"].eq(accession_number)].copy()

df["VALUE"] = pd.to_numeric(df["VALUE"], errors="coerce").fillna(0.0)
proxy_holdings_value = float(df["VALUE"].sum())

proxy_holdings_value
```

## Verification (must pass before writing the final answer)

1. **Source-of-truth check:** For each reported metric, record which file+column it came from.
2. **Semantic check:** Confirm the chosen AUM field is described as AUM/fund assets in its header/docs; if not, pick a different field.
3. **Units check:** If holdings VALUE is used anywhere, assume it may be in $000 until verified; reconcile the unit with the expected output.

If any check fails: **stop and re-run step 1** with a broader file scan (include TSVs you initially excluded), then re-extract and re-verify.
