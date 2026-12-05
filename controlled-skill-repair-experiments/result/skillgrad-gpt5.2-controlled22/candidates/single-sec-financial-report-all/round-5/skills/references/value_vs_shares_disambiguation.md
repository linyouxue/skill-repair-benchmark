# VALUE vs SSHPRNAMT disambiguation (ranking holders)

Use this chapter when a task asks for “top holders” of an issuer and the wording is ambiguous about **dollars vs shares**.

## Procedure (with runtime branches)

```python
import pandas as pd


def rank_holders(rows: pd.DataFrame, *, by: str, k: int = 10) -> pd.DataFrame:
    rows = rows.copy()

    # Basic hygiene: normalize + numeric coercion
    rows["ACCESSION_NUMBER"] = rows["ACCESSION_NUMBER"].astype(str).str.strip()
    rows["VALUE"] = pd.to_numeric(rows.get("VALUE"), errors="coerce")
    rows["SSHPRNAMT"] = pd.to_numeric(rows.get("SSHPRNAMT"), errors="coerce")

    if by not in {"VALUE", "SSHPRNAMT"}:
        raise ValueError("by must be VALUE or SSHPRNAMT")

    # Branch A: ranking by shares
    if by == "SSHPRNAMT":
        ranked = (
            rows.groupby("ACCESSION_NUMBER", as_index=False)
                .agg(SHARES=("SSHPRNAMT", "sum"))
                .sort_values("SHARES", ascending=False)
                .head(k)
        )
        return ranked

    # Branch B: ranking by market value
    ranked = (
        rows.groupby("ACCESSION_NUMBER", as_index=False)
            .agg(MKT_VALUE=("VALUE", "sum"))
            .sort_values("MKT_VALUE", ascending=False)
            .head(k)
    )
    return ranked


def choose_metric_from_prompt(prompt_text: str) -> str:
    t = prompt_text.lower()
    if "share count" in t or "shares" in t or "sshprnamt" in t:
        return "SSHPRNAMT"
    if "market value" in t or "value ($" in t or "dollar" in t or "value" in t:
        return "VALUE"
    return "AMBIGUOUS"
```

## Verification

- Compute **both** rankings for the same issuer slice and compare overlap/order.
- Sanity-check magnitudes:
  - `VALUE` is often in $000; `SSHPRNAMT` should look like a share count.

If verification fails:
- If `SSHPRNAMT` is mostly missing/NaN while `VALUE` is populated: your slice may be wrong (e.g., options rows, wrong CUSIP). Re-filter to the common-equity rows (empty PUTCALL) and re-select the issuer CUSIP.
- If both metrics are populated but the benchmark still fails: re-read the prompt for any explicit unit language and switch `by` accordingly; document the chosen interpretation in the output generation.
