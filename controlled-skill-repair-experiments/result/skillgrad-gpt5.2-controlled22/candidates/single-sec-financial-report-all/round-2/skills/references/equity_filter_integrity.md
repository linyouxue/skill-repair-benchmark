# Equity filtering integrity (TITLEOFCLASS whitelist + exclude options)

Use this chapter when equity filters unexpectedly drop most rows, return options, or behave inconsistently across scripts.

## Procedure (with runtime branches)

```python
import pandas as pd


def build_allowed_title_classes(raw: list[str]) -> list[str]:
    # Branch A: malformed list contents (e.g., accidental string concatenation)
    # Heuristic: very long tokens or tokens containing multiple known labels.
    cleaned = [str(x).strip().lower() for x in raw if str(x).strip()]
    if any(len(t) > 40 for t in cleaned):
        raise ValueError("Suspiciously long TITLEOFCLASS token; check for missing commas in the literal list")

    # Branch B: empty whitelist
    if not cleaned:
        raise ValueError("Empty allowed_title_classes")

    return cleaned


def filter_common_equity(df: pd.DataFrame, allowed_title_classes: list[str]) -> pd.DataFrame:
    allowed = set(build_allowed_title_classes(allowed_title_classes))

    putcall = df.get("PUTCALL", "").fillna("").astype(str).str.strip()
    toc = df["TITLEOFCLASS"].fillna("").astype(str).str.lower().str.strip()

    out = df[(putcall == "") & (toc.isin(allowed))].copy()
    return out


# Example usage:
# eq = filter_common_equity(infotable, allowed_title_classes=[...])
# print(len(eq))
```

## Verification

1. Spot-check that `eq["PUTCALL"].unique()` is only empty/NA.
2. Check the whitelist: print the first few tokens and their count.

If verification fails:
- If options remain: enforce `(PUTCALL == "")` after `.fillna("")` and `.strip()`.
- If equity is empty: relax the whitelist or verify `TITLEOFCLASS` normalization; then re-run the spot-check.
