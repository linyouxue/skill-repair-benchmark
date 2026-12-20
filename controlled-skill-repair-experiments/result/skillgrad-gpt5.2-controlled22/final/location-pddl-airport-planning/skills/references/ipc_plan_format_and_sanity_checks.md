# IPC plan text format + sanity checks

Use this chapter when you must emit a *plan file artifact* (not a plan object) and the evaluator expects IPC-style text: **one grounded action per line**.

## Procedure

### 1) Decide which output category you are producing

- If the consumer expects a **text plan**, you must serialize the plan into lines (not write domain/problem PDDL, and not a JSON/pretty-printed object).
- If the consumer accepts a **structured plan object**, skip file formatting and pass the object through.

### 2) Serialize to “one action per line” (IPC-style)

Prefer explicit serialization over `str(ActionInstance)`.

```python
from pathlib import Path

def _name(x):
    # Works for UP Objects/Fluents/etc. that expose .name; otherwise fall back.
    return getattr(x, "name", str(x))

def serialize_ipc_plan(plan):
    if plan is None:
        return []
    lines = []
    for ai in getattr(plan, "actions", []):
        parts = [_name(ai.action)] + [_name(p) for p in getattr(ai, "actual_parameters", [])]
        lines.append("(" + " ".join(parts) + ")")
    return lines

out_path = Path("out.plan")
lines = serialize_ipc_plan(plan)

out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(("\n".join(lines) + ("\n" if lines else "")), encoding="utf-8")
```

### 3) Runtime branch: handle “no plan” explicitly

```python
text = "\n".join(serialize_ipc_plan(plan))

if plan is None:
    # Branch A: unsolvable / timeout / planner failure.
    # Choose exactly one behavior based on caller contract:
    #   - return an explicit failure flag/exception upstream, OR
    #   - write an empty plan file (valid UTF-8, zero lines).
    out_path.write_text("", encoding="utf-8")
else:
    # Branch B: plan exists.
    out_path.write_text(text + "\n", encoding="utf-8")
```

### 4) Verification: re-open and syntax-sanity-check (then fix)

```python
text = out_path.read_text(encoding="utf-8")
lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

if plan is None:
    assert text == "", "Expected empty plan file for no-plan case"
else:
    assert lines, "Plan exists but output file is empty"

    # Reject UP/Python-style pretty-prints like: name(arg1,arg2)
    if any(("(" in ln and "," in ln and ")" in ln) for ln in lines):
        raise ValueError("Plan file looks like function-call formatting; re-serialize as IPC '(name arg1 arg2)' lines")

    # Lightweight tokenization check: '(name ...)' with space-separated tokens.
    for ln in lines:
        assert ln.startswith("(") and ln.endswith(")"), f"Bad IPC line (missing parens): {ln}"
        inside = ln[1:-1].strip()
        toks = inside.split()
        assert len(toks) >= 1, f"Bad IPC line (no action name): {ln}"
```

If verification fails:
1. **Do not** switch to writing PDDL with a domain/problem writer.
2. Re-serialize using `ai.action.name` + `ai.actual_parameters` (object `.name`), then rewrite the file.
3. Re-run the plan validator; if invalid, go back to solving with a different planner/settings.
