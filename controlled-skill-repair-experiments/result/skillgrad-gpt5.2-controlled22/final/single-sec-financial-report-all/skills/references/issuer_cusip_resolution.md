# Issuer → CUSIP resolution for 13F holder rankings

Use this chapter when you have an issuer/company name (possibly fuzzy) but must pick the **correct CUSIP/security** before ranking holders/managers.

## Procedure (with runtime branches)

```python
import pandas as pd


def resolve_cusips_for_issuer(
    infotable_q: pd.DataFrame,
    *,
    issuer_query: str,
    k: int = 5,
    require_common_equity: bool = True,
) -> pd.DataFrame:
    """Return top candidate CUSIPs for an issuer query within a single quarter."""

    df = infotable_q.copy()

    # Normalize
    df["NAMEOFISSUER"] = df["NAMEOFISSUER"].fillna("").astype(str)
    df["TITLEOFCLASS"] = df.get("TITLEOFCLASS", "").fillna("").astype(str)
    df["PUTCALL"] = df.get("PUTCALL", "").fillna("").astype(str).str.strip()
    df["CUSIP"] = df["CUSIP"].fillna("").astype(str).str.strip().str.upper()

    df["VALUE"] = pd.to_numeric(df.get("VALUE"), errors="coerce").fillna(0.0)
    df["SSHPRNAMT"] = pd.to_numeric(df.get("SSHPRNAMT"), errors="coerce")

    # 1) Query slice
    q = issuer_query.strip()
    cand = df.loc[df["NAMEOFISSUER"].str.contains(q, case=False, na=False)].copy()
    if cand.empty:
        raise ValueError(f"No INFOTABLE rows match issuer query: {issuer_query!r}")

    # 2) Branch A: enforce common-equity slice (recommended for holder rankings)
    if require_common_equity:
        cand = cand.loc[cand["PUTCALL"].eq("")].copy()

    # 3) Score each CUSIP by dominance (VALUE by default; fallback to shares)
    by_value = (
        cand.groupby("CUSIP", as_index=False)
            .agg(
                TOTAL_VALUE=("VALUE", "sum"),
                TOTAL_SHARES=("SSHPRNAMT", "sum"),
                EXAMPLE_ISSUER=("NAMEOFISSUER", "first"),
                EXAMPLE_CLASS=("TITLEOFCLASS", "first"),
                ROWS=("CUSIP", "size"),
            )
    )

    # Branch B: if VALUE is all zeros/missing (unlikely, but possible), rank by shares
    if float(by_value["TOTAL_VALUE"].max()) <= 0:
        ranked = by_value.sort_values("TOTAL_SHARES", ascending=False).head(k)
        ranked["RANKED_BY"] = "SSHPRNAMT"
        return ranked

    ranked = by_value.sort_values("TOTAL_VALUE", ascending=False).head(k)
    ranked["RANKED_BY"] = "VALUE"
    return ranked


def choose_one_cusip(candidates: pd.DataFrame) -> str:
    """Pick one CUSIP or raise when ambiguous."""
    if candidates.empty:
        raise ValueError("No CUSIP candidates")

    # Branch A: clear winner by dominance
    if len(candidates) == 1:
        return str(candidates.iloc[0]["CUSIP"]).strip()

    top = candidates.iloc[0]
    second = candidates.iloc[1]

    # Use a conservative dominance threshold; otherwise treat as ambiguous
    top_score = float(top["TOTAL_VALUE"]) if top["RANKED_BY"].iloc[0] == "VALUE" else float(top["TOTAL_SHARES"])
    second_score = float(second["TOTAL_VALUE"]) if second["RANKED_BY"].iloc[0] == "VALUE" else float(second["TOTAL_SHARES"])

    if second_score == 0:
        return str(top["CUSIP"]).strip()

    if (top_score / second_score) >= 1.2:
        return str(top["CUSIP"]).strip()

    # Branch B: ambiguous (likely multiple share classes or similar issuers)
    raise ValueError(
        "Ambiguous issuer→CUSIP mapping; return multiple candidates with TITLEOFCLASS labels "
        "or refine issuer_query to match the intended security"
    )
```

## Verification

1. Print the top candidate table with `CUSIP`, `EXAMPLE_ISSUER`, `EXAMPLE_CLASS`, and dominance metric.
2. Confirm the chosen security description matches the intended issuer and share class (e.g., common stock vs preferred vs ADR).
3. After choosing `CUSIP`, re-slice `INFOTABLE` to that `CUSIP` and verify it has non-trivial holdings (sum of VALUE or shares > 0) in the quarter.

If verification fails:
- If the issuer/class strings don’t match the intended security: refine `issuer_query` or add a `TITLEOFCLASS` filter, then re-run resolution.
- If dominance is not clear: do **not** pick by row frequency; return multiple CUSIPs labeled by class, or require the caller to specify which class.
