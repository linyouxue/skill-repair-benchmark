# Quarter-scoped 13F TSV paths (quarter-aware scripts)

Use this chapter when a helper script reads SEC 13F TSVs from disk and the task is quarter-specific.

## Goal

- Every read of `COVERPAGE.tsv` / `INFOTABLE.tsv` must be scoped to the requested quarter.
- No hardcoded quarter strings in reusable helpers.
- If the script accepts `--quarter`, it must affect the paths.

## Reference layout

Assume a root like:

- `{data_root}/{quarter}/COVERPAGE.tsv`
- `{data_root}/{quarter}/INFOTABLE.tsv`

## Procedure (with runtime branches)

```python
import argparse
from pathlib import Path
import pandas as pd


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--quarter", required=True)
    p.add_argument("--data_root", default="/root")
    return p.parse_args()


def load_quarter_tsvs(data_root: str, quarter: str):
    base = Path(data_root) / quarter
    coverpage_path = base / "COVERPAGE.tsv"
    infotable_path = base / "INFOTABLE.tsv"

    # Branch A: quarter directory missing / wrong quarter
    if not base.exists():
        raise FileNotFoundError(f"Quarter directory not found: {base}")

    # Branch B: quarter directory exists but required files missing
    missing = [p for p in (coverpage_path, infotable_path) if not p.exists()]
    if missing:
        raise FileNotFoundError(f"Missing required TSV(s): {missing}")

    coverpage = pd.read_csv(coverpage_path, sep="\t", dtype=str)
    infotable = pd.read_csv(infotable_path, sep="\t", dtype=str)
    return coverpage, infotable


if __name__ == "__main__":
    args = parse_args()
    coverpage, infotable = load_quarter_tsvs(args.data_root, args.quarter)
    print(len(coverpage), len(infotable))
```

## Verification

1. Print the resolved paths (or log them) and confirm they include the requested `quarter`.
2. Assert that `infotable["ACCESSION_NUMBER"].nunique()` is > 0.

If verification fails:
- If paths do not include the quarter: thread the `quarter` argument through your call chain until it reaches the file-path construction.
- If the quarter directory/files are missing: re-check the directory listing and the exact quarter string expected by the dataset.
