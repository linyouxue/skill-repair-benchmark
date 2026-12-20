# IPC plan text format + sanity checks

Use this chapter when you must emit a *plan file artifact* (not a plan object) and the evaluator expects IPC-style text: **one grounded action per line**.

## Procedure

### 1) Decide which output category you are producing

- If the consumer expects a **text plan**, you must serialize the plan into lines (not write domain/problem PDDL, and not a JSON/pretty-printed object).
- If the consumer accepts a **structured plan object**, skip file formatting and pass the object through.

### 2) Serialize to “one action per line”

```python
from pathlib import Path

def serialize_ipc_plan(plan):
    # Unified Planning SequentialPlan exposes .actions (ActionInstance list).
    if plan is None:
        return []
    return [str(ai).strip() for ai in getattr(plan, "actions", [])]

out_path = Path("out.plan")
lines = serialize_ipc_plan(plan)

out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(("\n".join(lines) + ("\n" if lines else "")), encoding="utf-8")
```

### 3) Runtime branch: handle “no plan” explicitly

```python
if plan is None:
    # Branch A: unsolvable / timeout / planner failure.
    # Choose exactly one behavior based on caller contract:
    #   - return an explicit failure flag/exception upstream, OR
    #   - write an empty plan file (valid UTF-8, zero lines).
    out_path.write_text("", encoding="utf-8")
else:
    # Branch B: plan exists.
    lines = [str(ai).strip() for ai in plan.actions]
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
```

### 4) Verification: re-open and sanity-check

```python
text = out_path.read_text(encoding="utf-8")
nonempty_lines = [ln for ln in text.splitlines() if ln.strip()]

if plan is None:
    assert text == "", "Expected empty plan file for no-plan case"
else:
    assert nonempty_lines, "Plan exists but output file is empty"
    assert all("(" in ln or " " in ln for ln in nonempty_lines), "Lines do not look like grounded actions"
```

If the verification fails:
1. **Do not** switch to writing PDDL with a domain/problem writer.
2. Re-serialize using `plan.actions` / action-instance strings.
3. Re-run the validator on the plan; if the plan is invalid, go back to solving with a different planner/settings.
