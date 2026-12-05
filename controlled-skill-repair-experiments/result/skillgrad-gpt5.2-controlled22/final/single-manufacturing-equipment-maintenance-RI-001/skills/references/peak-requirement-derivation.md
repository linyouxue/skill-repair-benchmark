# Peak requirement derivation (avoid over-generalizing alloy-scoped guidance)

Use this chapter when you must compute peak-temperature compliance and the handbook language might be scoped (eutectic vs lead-free, paste-specific guidance, “~X°C above melting/liquidus”).

## Goal

Derive `required_min_peak_c` in a way that is faithful to the handbook’s scope. Do not default to `liquidus + margin` unless the handbook explicitly defines that rule for the alloy/paste in question.

## Procedure

1. Identify the alloy/paste context (from handbook section heading, profile family, or prompt inputs).
2. Extract peak requirement rule(s) from the matching context:
   - absolute minimum peak, or
   - margin above melting/liquidus, or
   - a recommended peak range.
3. If multiple rules apply, compute the strictest *enforceable* minimum requirement.
4. If you cannot establish scope (e.g., sentence about a specific alloy but your runs use unknown alloy), treat the requirement as a blocking dependency and escalate retrieval.

## Runnable example

```python

def derive_required_min_peak(liquidus_c, rule):
    """rule: dict with optional keys: abs_min_peak_c, margin_above_liquidus_c, scope_ok"""
    if not rule.get("scope_ok", False):
        return None

    candidates = []
    if rule.get("abs_min_peak_c") is not None:
        candidates.append(float(rule["abs_min_peak_c"]))
    if rule.get("margin_above_liquidus_c") is not None and liquidus_c is not None:
        candidates.append(float(liquidus_c) + float(rule["margin_above_liquidus_c"]))

    return max(candidates) if candidates else None

# Branch A: scope verified, margin rule applies
rule_a = {"scope_ok": True, "abs_min_peak_c": None, "margin_above_liquidus_c": 20}
print(derive_required_min_peak(183, rule_a))

# Branch B: scope not verified (e.g., eutectic-only sentence but unknown alloy)
rule_b = {"scope_ok": False, "abs_min_peak_c": None, "margin_above_liquidus_c": 20}
print(derive_required_min_peak(183, rule_b))
```

## Runtime branches you must implement

- **Branch A (scope verified):** apply the rule(s) and compute `required_min_peak_c`.
- **Branch B (scope ambiguous/mismatched):** set `required_min_peak_c = None` and *stop* compliance evaluation that depends on it; escalate handbook retrieval (search headings/tables for alloy-specific peak guidance).

## Verification (with corrective action)

1. Verify that every non-null `required_min_peak_c` has:
   - an extracted source quote/page reference, and
   - a recorded scope condition that matches the alloy/paste used.
2. If verification fails:
   - revert `required_min_peak_c` to `None`,
   - broaden handbook search terms (Tp, peak, max product temp, margin above liquidus/melting, alloy name),
   - re-derive using the correctly scoped rule before writing any dependent pass/fail outputs.

```python

def verify_peak_rule(required_min_peak_c, source_ref, scope_ok):
    if required_min_peak_c is None:
        return True
    assert source_ref, "missing source reference for non-null required_min_peak_c"
    assert scope_ok is True, "non-null required_min_peak_c but scope_ok is not True"
    return True

verify_peak_rule(203.0, source_ref="handbook p.12", scope_ok=True)
```
