# AUM vs 13F holdings total market value (metadata-guided)

Use this chapter when a question asks for **“AUM”** (or “fund details including AUM”) and you must decide whether to use a **fund-level summary field** vs aggregating the **INFOTABLE holdings**.

## Procedure: locate the dataset-defined fund metric (with branches)

```python
import json
from pathlib import Path
import pandas as pd


def find_aum_like_field(meta: dict) -> list[tuple[str, str]]:
    """Return candidate (table, column) pairs whose names look AUM/total-value-like."""
    hits = []
    tables = meta.get("tables", {}) if isinstance(meta, dict) else {}
    for table_name, info in tables.items():
        cols = info.get("columns", {}) if isinstance(info, dict) else {}
        for col in cols.keys():
            key = f"{table_name}.{col}".lower()
            if any(tok in key for tok in ["aum", "total", "totalvalue", "total_value", "value", "marketvalue"]):
                hits.append((table_name, col))
    return hits


def load_tsv(root: Path, table_name: str) -> pd.DataFrame:
    path = root / f"{table_name}.tsv"
    return pd.read_csv(path, sep="\t", dtype=str)


quarter_root = Path("/root") / "<quarter>"  # replace at runtime
meta_path = quarter_root / "FORM13F_metadata.json"
meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}

files = {p.stem for p in quarter_root.glob("*.tsv")}
print("tsv tables present:", sorted(files))

candidates = find_aum_like_field(meta)
print("metadata candidates:", candidates[:20])

# Branch A: metadata suggests a summary/submission table exists on disk
preferred_tables = [t for t in ["SUMMARYPAGE", "SUBMISSION", "COVERPAGE"] if t in files]
if preferred_tables:
    table = preferred_tables[0]
    df = load_tsv(quarter_root, table)
    print("loaded", table, "columns:", list(df.columns)[:30])

    # Try to select an AUM-like column if present
    possible_cols = [c for c in df.columns if any(tok in c.lower() for tok in ["aum", "total", "totalvalue", "value"])]
    print("possible cols:", possible_cols)

    # You will still need to restrict to the accession/fund row(s) for your manager.

# Branch B: no summary/submission table exists → you may need an INFOTABLE aggregation
else:
    infotable = load_tsv(quarter_root, "INFOTABLE") if "INFOTABLE" in files else None
    if infotable is None:
        raise FileNotFoundError("INFOTABLE.tsv missing; cannot compute holdings total")
    # Defer filtering/grouping to the calling pipeline (accession number, options, etc.)
    print("fallback: use holdings total market value from INFOTABLE")
```

## Runtime branches (how to decide)

### Branch 1 — Summary/submission field exists and matches semantics
Use that field as the answer for “AUM” **if** the metadata/column description indicates it is a fund-level total (e.g., total value, total assets, reported AUM).

**Verification:**
- Confirm the metric is at the fund/filing level (one row per accession or per filer), not per holding line.
- Confirm units (often thousands of dollars) from metadata or README.

**If verification fails:** switch to Branch 2 and label the alternative clearly.

### Branch 2 — No dedicated fund-level AUM field exists
Compute `SUM(VALUE)` over the relevant holdings universe and **label it as**:
- “13F reported holdings total market value” / “total reported long position value”,
not “AUM”.

**Verification:**
- Recompute the sum via an independent method (e.g., pandas vs duckdb) and ensure they match.

**If verification fails:** check dtype parsing (VALUE may be string), missing rows due to accession mismatch, and whether VALUE is reported in thousands.

## Final pre-write check (semantic alignment)

Before writing the answer:
1. Write down the exact dataset field you used (e.g., `SUMMARYPAGE.TOTALVALUE` or `SUM(INFOTABLE.VALUE)`),
2. Ensure the answer label matches that field’s meaning.

If you cannot justify calling the value “AUM,” do not: return the correct dataset-defined metric name or explicitly state it is a holdings-total proxy.
