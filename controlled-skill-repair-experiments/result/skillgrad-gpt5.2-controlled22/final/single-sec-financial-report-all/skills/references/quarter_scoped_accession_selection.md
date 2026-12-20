# Quarter-scoped accession selection (filter before fuzzy match)

Use this chapter when you must pick a single filing/accession for a manager/fund for a **specific quarter** and the dataset contains multiple quarters, amendments, or similarly named entities.

## Procedure (with runtime branches)

```python
import pandas as pd


def choose_accession_for_quarter(
    coverpage: pd.DataFrame,
    target_report_date: str,
    score_fn,
    min_score: float | None = None,
) -> str:
    """Return a single ACCESSION_NUMBER for the requested report date."""

    required = {"ACCESSION_NUMBER", "REPORTCALENDARORQUARTER", "FILINGMANAGER_NAME"}
    missing = required - set(coverpage.columns)
    if missing:
        raise KeyError(f"coverpage missing columns: {sorted(missing)}")

    # Branch A: enforce the quarter first
    scoped = coverpage.loc[coverpage["REPORTCALENDARORQUARTER"].eq(target_report_date)].copy()
    if scoped.empty:
        raise ValueError(f"No filings for target report date: {target_report_date}")

    scoped["SCORE"] = scoped["FILINGMANAGER_NAME"].fillna("").map(score_fn)

    # Branch B: optional minimum score gate
    if min_score is not None:
        scoped = scoped.loc[scoped["SCORE"] >= float(min_score)]
        if scoped.empty:
            raise ValueError("All in-quarter candidates fell below min_score; widen keywords or change scoring")

    # Branch C: deterministic tie-break (within quarter)
    # If SCORE ties, prefer a stable attribute (e.g., larger total value if present).
    tie_cols = ["SCORE"]
    if "TABLEVALUETOTAL" in scoped.columns:
        scoped["TABLEVALUETOTAL"] = pd.to_numeric(scoped["TABLEVALUETOTAL"], errors="coerce")
        tie_cols.append("TABLEVALUETOTAL")

    chosen = scoped.sort_values(tie_cols, ascending=[False] * len(tie_cols)).iloc[0]

    accession = str(chosen["ACCESSION_NUMBER"]).strip()

    # Guardrail: refuse cross-quarter leakage
    assert str(chosen["REPORTCALENDARORQUARTER"]).strip() == target_report_date

    return accession


# Example:
# accession = choose_accession_for_quarter(coverpage, target_report_date, score_fn, min_score=0.6)
```

## Verification

1. After choosing `accession`, re-load (or re-filter) the quarter-scoped coverpage row for that accession.
2. Assert there is exactly one matching row and its `REPORTCALENDARORQUARTER == target_report_date`.

If verification fails:
- If report date mismatches: your pipeline is mixing quarter-scoped and unscoped coverpage; move the quarter filter earlier and delete any “best overall” fallback.
- If multiple rows match the same accession: de-duplicate coverpage on `ACCESSION_NUMBER` (or include amendment identifiers) before selecting, then re-run selection.
