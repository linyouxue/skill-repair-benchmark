# Top buys / sells tables across quarters

Use this chapter when you need rankings like "top increases" and "top decreases" between two quarters.

## Procedure (with runtime branches)

```python
import pandas as pd


def aggregate_by_cusip(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["VALUE"] = df["VALUE"].astype(float)
    out = df.groupby("CUSIP", as_index=False).agg(NAMEOFISSUER=("NAMEOFISSUER", "first"), VALUE=("VALUE", "sum"))
    return out


def top_changes(cur: pd.DataFrame, base: pd.DataFrame, k: int = 10):
    cur = aggregate_by_cusip(cur).rename(columns={"VALUE": "VALUE_cur"})
    base = aggregate_by_cusip(base).rename(columns={"VALUE": "VALUE_base"})

    merged = cur.merge(base, on="CUSIP", how="outer", suffixes=("", "_base")).fillna({"VALUE_cur": 0.0, "VALUE_base": 0.0})
    merged["NAMEOFISSUER"] = merged["NAMEOFISSUER"].fillna(merged.get("NAMEOFISSUER_base"))

    merged["ABS_CHANGE"] = merged["VALUE_cur"] - merged["VALUE_base"]

    # Branch A: new positions / fully sold classification
    merged["CHANGE_CLASS"] = "changed"
    merged.loc[(merged["VALUE_base"] == 0) & (merged["VALUE_cur"] > 0), "CHANGE_CLASS"] = "new"
    merged.loc[(merged["VALUE_base"] > 0) & (merged["VALUE_cur"] == 0), "CHANGE_CLASS"] = "sold"

    # Branch B: percent change only defined when baseline > 0
    merged["PCT_CHANGE"] = merged["ABS_CHANGE"] / merged["VALUE_base"].where(merged["VALUE_base"] > 0)

    buys = merged[merged["ABS_CHANGE"] > 0].sort_values("ABS_CHANGE", ascending=False).head(k)
    sells = merged[merged["ABS_CHANGE"] < 0].sort_values("ABS_CHANGE", ascending=True).head(k)

    return buys, sells, merged


# Example usage:
# buys, sells, all_changes = top_changes(cur_df, base_df, k=5)
# print(buys[["CUSIP","NAMEOFISSUER","ABS_CHANGE","CHANGE_CLASS"]])
# print(sells[["CUSIP","NAMEOFISSUER","ABS_CHANGE","CHANGE_CLASS"]])
```

## Verification

- Verify `sells["ABS_CHANGE"].max() < 0` and is close to 0 (least negative) only at the bottom; the first row should be the most negative.
- Verify that rows with `CHANGE_CLASS == "new"` have `VALUE_base == 0` and `VALUE_cur > 0`.

If verification fails:
- If sells include positive changes: your sell filter is wrong; re-apply `ABS_CHANGE < 0` before sorting.
- If new/sold classification looks wrong: check that missing values were filled with 0 *before* classifying.
