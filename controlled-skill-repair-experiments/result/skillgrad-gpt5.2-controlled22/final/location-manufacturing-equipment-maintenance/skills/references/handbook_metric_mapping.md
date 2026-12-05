# Handbook metric mapping: definition → threshold basis → enforceable limits

Use this chapter when you must determine compliance to a handbook “allowable limit” but the handbook wording and dataset fields don’t line up 1:1 (e.g., “TAL” vs “wetting time” vs “time above melting point”, “liquidus” vs “melting point”).

## Goal

Produce a small, explicit mapping config that answers:
1. **What** metric is being checked (name + definition).
2. **Which temperature threshold** to use (basis + alloy/offset rule).
3. **Which min/max values** are enforceable limits (not just typical guidance).

## Procedure (with runtime branches)

1. Identify the metric term in the prompt (e.g., "TAL", "wetting time", "time above liquidus").
2. Find the handbook’s **definition sentence** for that term.
3. Branch on what the handbook anchors the metric to:
   - **Branch A (liquidus-based):** threshold is the alloy’s liquidus temperature (possibly plus an offset).
   - **Branch B (melting-point-based):** threshold is the alloy’s melting point (e.g., eutectic vs non-eutectic) or a handbook-provided constant.
4. Find the handbook’s **allowable limit** statement/table for that metric:
   - If the only value you can find is labelled “typical”, “recommended”, “for most pastes”, etc., treat it as **guidance**, not a hard compliance gate.
5. Map to available dataset fields:
   - If MES provides `solder_liquidus_c`, use it only if Branch A applies.
   - If Branch B applies and the dataset doesn’t provide melting point, you must either (a) find it in the handbook for the alloy class in question, or (b) explicitly declare the missing input and avoid making up a threshold.

## Runnable Python scaffold

```python
def build_metric_cfg(prompt_metric: str,
                     handbook: dict,
                     mes_fields: dict,
                     alloy: dict | None = None):
    """Return a config dict or raise with the missing piece.

    handbook: extracted facts, e.g. {"definitions": {...}, "limits": {...}}
    mes_fields: e.g. {"solder_liquidus_c": 217.0}
    alloy: optional alloy metadata (family, melt/liquidus temps if known)
    """

    # 1) Definition must exist
    definition = handbook.get("definitions", {}).get(prompt_metric)
    if not definition:
        raise ValueError(f"Missing handbook definition for metric: {prompt_metric}")

    # 2) Determine threshold basis
    basis = definition.get("basis")  # "liquidus" or "melting_point" or "liquidus_plus_offset"
    offset_c = float(definition.get("offset_c", 0.0) or 0.0)

    if basis in ("liquidus", "liquidus_plus_offset"):
        if "solder_liquidus_c" not in mes_fields:
            raise ValueError("Need solder_liquidus_c for liquidus-based metric")
        thr_c = float(mes_fields["solder_liquidus_c"]) + offset_c
    elif basis == "melting_point":
        mp = None
        if alloy and alloy.get("melting_point_c") is not None:
            mp = float(alloy["melting_point_c"])
        elif handbook.get("alloy_melting_points_c", {}).get(alloy.get("family") if alloy else None) is not None:
            mp = float(handbook["alloy_melting_points_c"][alloy["family"]])
        if mp is None:
            raise ValueError("Need melting point (from alloy metadata or handbook) for melting-point-based metric")
        thr_c = mp
    else:
        raise ValueError(f"Unknown basis: {basis}")

    # 3) Limits must be enforceable
    lim = handbook.get("limits", {}).get(prompt_metric)
    if not lim:
        raise ValueError(f"Missing handbook allowable limits for metric: {prompt_metric}")

    if lim.get("kind") != "allowable_limit":
        # runtime branch: guidance only
        return {
            "metric": prompt_metric,
            "definition": definition,
            "threshold_c": thr_c,
            "min_s": None,
            "max_s": None,
            "is_typical_guidance": True,
        }

    return {
        "metric": prompt_metric,
        "definition": definition,
        "threshold_c": thr_c,
        "min_s": float(lim.get("min_s")) if lim.get("min_s") is not None else None,
        "max_s": float(lim.get("max_s")) if lim.get("max_s") is not None else None,
        "is_typical_guidance": False,
    }

# Verification step (prescribes next action)
try:
    cfg = build_metric_cfg(
        prompt_metric="TAL",
        handbook={
            "definitions": {"TAL": {"basis": "liquidus", "offset_c": 0}},
            "limits": {"TAL": {"kind": "allowable_limit", "min_s": 30, "max_s": 60}},
        },
        mes_fields={"solder_liquidus_c": 217.0},
        alloy=None,
    )
    assert cfg["threshold_c"] is not None
    assert (cfg["is_typical_guidance"] is False) and (cfg["min_s"] is not None)
except Exception as e:
    # If this fires: go back to the handbook and extract the missing definition/limit,
    # or declare the missing threshold basis input rather than guessing.
    raise
```

## Verification checklist (do not skip)

After you compute compliance statuses:

1. Re-state (in a comment or notes) the mapping you used: “Metric X is defined as time above Y °C (basis Z) with allowable limits [min,max].”
2. If your mapping relied on a value described as “typical / recommended”, **stop** treating it as a hard limit.
3. If `threshold_c` came from MES liquidus but the handbook definition says melting point, **stop** and obtain melting point/alloy mapping; then recompute.

If any check fails, the corrective action is always the same: **replace guessed mapping with an explicit config extracted from the correct handbook section/table**, then recompute and regenerate outputs.
