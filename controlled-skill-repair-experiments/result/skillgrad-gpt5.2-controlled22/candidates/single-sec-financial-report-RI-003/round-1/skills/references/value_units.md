# 13F VALUE units: normalize before “dollar value” calculations

Use this when a task asks for “dollar value”, “value increase/decrease”, or a
ranking by value change across quarters.

## Core rule

The 13F `VALUE` field is commonly reported in **thousands of dollars**. Treating
it as dollars without stating/normalizing units can yield answers off by 1,000
that still look directionally correct.

## Procedure (with branches)

### 1) Decide what unit the *task* expects

- If the prompt explicitly says “in thousands”, keep values in thousands.
- If the prompt says “dollars” or shows examples in full dollars, convert.
- If unspecified, state your unit assumption in the answer and keep it
  consistent throughout the computation.

### 2) Runtime branch: normalize or keep raw

```python
import pandas as pd

def normalize_value(df: pd.DataFrame, value_col: str = "VALUE", unit: str = "thousands") -> pd.DataFrame:
    out = df.copy()
    out[value_col] = pd.to_numeric(out[value_col], errors="coerce")
    if unit == "dollars":
        out[value_col] = out[value_col] * 1000
    elif unit == "thousands":
        pass
    else:
        raise ValueError("unit must be 'dollars' or 'thousands'")
    return out

# Branch choice controlled by what the task expects
unit = "dollars"  # or "thousands"
current = normalize_value(current_df, unit=unit)
baseline = normalize_value(baseline_df, unit=unit)
```

### 3) Verification and next action on failure

After normalization, verify both quarters use the *same* unit and that deltas
are computed from the normalized column.

- If you discover one quarter was normalized and the other wasn’t: re-run the
  normalization step for both inputs and recompute deltas/rankings.
- If rankings look suspiciously scaled (e.g., exactly 1,000x off from expected
  magnitude): switch the unit assumption, re-normalize both quarters, and
  explicitly report the unit in the final answer.
