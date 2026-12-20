# Quarter-scoped I/O for 13F helpers

Use this when correctness depends on reading the *intended quarter’s* files (or
comparing two quarters). The goal is to prevent plausible-but-wrong outputs
caused by helpers reading a fixed/global path or a stale quarter.

## Procedure: verify a helper actually uses the requested quarter

### 1) Inspect or instrument the helper to reveal resolved paths

- If you can read the script, locate where it loads files and confirm every
  read is constructed from `--quarter` / `--baseline_quarter` (or a `--data_root`
  argument).
- If uncertain, add or enable a debug print of the resolved input file paths.

Example debug snippet (add near the file reads):

```python
from pathlib import Path

def quarter_path(data_root: str, quarter: str, filename: str) -> Path:
    return Path(data_root) / quarter / filename

data_root = args.data_root if hasattr(args, "data_root") else "/root"
input_path = quarter_path(data_root, args.quarter, "INFOTABLE.tsv")
print(f"[debug] reading: {input_path}")
```

### 2) Runtime branch: fixed/global path vs quarter-scoped path

Run the helper once and check the debug output.

- **Branch A (bad):** the printed path does *not* include the requested quarter
  directory (e.g., `/root/INFOTABLE.tsv` or an unqualified relative path).
  - Corrective action: patch the script so every input read is built from
    `Path(data_root) / quarter / <filename>` (and do the same for the baseline
    quarter where applicable). Re-run with debug prints.

- **Branch B (good):** the printed path includes `/root/<quarter>/...` (or your
  chosen data root) for every input.
  - Proceed to sanity checks below.

### 3) Sanity checks for quarter alignment (cheap, catches silent misreads)

Run one or more checks that are hard to pass if the wrong quarter was read.

```python
import pandas as pd

infotable = pd.read_csv(input_path, sep="\t", dtype=str)
print("rows:", len(infotable))

# Optional: if the helper uses a cover page TSV/CSV, check its report period.
# (Use the actual filename used by your bundle’s dataset.)
cover_path = quarter_path(data_root, args.quarter, "COVERPAGE.tsv")
if cover_path.exists():
    cover = pd.read_csv(cover_path, sep="\t", dtype=str)
    print("report period:", cover.get("REPORTCALENDARORQUARTER", [None])[0])
```

Verification and next action on failure:

- If `rows == 0`, or the report period field is missing/unexpected:
  1) confirm the quarter string matches an existing `/root/<quarter>` directory,
  2) list the directory to confirm the expected filenames exist,
  3) re-check the helper’s path construction (it may be reading a different
     file than you think).
- If the sanity checks pass, lock in the quarter(s) used and continue analysis.

## Cross-quarter comparisons: verify both quarters and both accessions

When comparing two quarters, repeat the steps above for *both* the current and
baseline quarters. Additionally, confirm each accession number corresponds to
its quarter by checking the filing’s cover page report period (or the
quarter-specific metadata table in your dataset).
