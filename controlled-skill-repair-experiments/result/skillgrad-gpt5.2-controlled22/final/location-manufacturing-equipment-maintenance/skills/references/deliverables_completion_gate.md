# Deliverables completion gate (multi-file JSON contract)

Use this when the task requires writing **multiple exact-path output files** (e.g., `/app/output/q01.json` …) with strict schemas.

## Goal

Prevent “correct work, zero deliverables” failures by:
1) writing schema stubs early, and 2) running an end-of-run gate that proves every required file exists and matches the contract.

## Procedure (contract → stubs → final → verification)

### Step 0 — Declare the contract

Create a contract dict keyed by **exact path**. Each entry declares top-level type and required keys.

```python
from dataclasses import dataclass
from typing import Literal

JsonTop = Literal["object", "array"]

@dataclass(frozen=True)
class Contract:
    top: JsonTop
    required_keys: tuple[str, ...]  # for object items (or array element objects)

contract = {
    "/app/output/q01.json": Contract(top="object", required_keys=("a", "b")),
    "/app/output/q02.json": Contract(top="array", required_keys=("run_id", "status")),
}
```

### Step 1 — Write schema stubs early

Write valid JSON placeholders before heavy computation.

```python
import json
from pathlib import Path

def write_json(path: str, data) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")

for path, c in contract.items():
    if c.top == "object":
        stub = {k: None for k in c.required_keys}
    else:
        stub = []
    write_json(path, stub)
```

### Step 2 — Verification gate (runtime branches)

This gate must run at the end. It checks existence, JSON loadability, top-level type, required keys, and NaN/Inf.

```python
import json
import math
from pathlib import Path

errors: list[str] = []

def has_nan_inf(x) -> bool:
    if isinstance(x, float):
        return math.isnan(x) or math.isinf(x)
    if isinstance(x, dict):
        return any(has_nan_inf(v) for v in x.values())
    if isinstance(x, list):
        return any(has_nan_inf(v) for v in x)
    return False

for path, c in contract.items():
    p = Path(path)

    # Branch A: missing file
    if not p.exists():
        errors.append(f"missing: {path}")
        continue

    # Branch B: invalid JSON
    try:
        data = json.loads(p.read_text())
    except Exception as e:
        errors.append(f"invalid_json: {path}: {e}")
        continue

    # Branch C: wrong top-level type
    if (c.top == "object" and not isinstance(data, dict)) or (c.top == "array" and not isinstance(data, list)):
        errors.append(f"wrong_top_level: {path} expected {c.top}")
        continue

    # Branch D: missing required keys
    if c.top == "object":
        missing = [k for k in c.required_keys if k not in data]
        if missing:
            errors.append(f"missing_keys: {path}: {missing}")
            continue
    else:
        # if array of objects, enforce keys on each element that is a dict
        for i, el in enumerate(data):
            if isinstance(el, dict):
                missing = [k for k in c.required_keys if k not in el]
                if missing:
                    errors.append(f"missing_keys: {path}[{i}]: {missing}")
                    break

    # Branch E: NaN/Inf present
    if has_nan_inf(data):
        errors.append(f"nan_or_inf: {path}")

# Verification step (prescribes next action)
if errors:
    # Corrective action: regenerate the affected files by (1) writing schema-correct placeholders,
    # (2) fixing rounding/null conversions, and (3) rerunning this gate until errors is empty.
    raise SystemExit("Deliverables gate failed: " + "; ".join(errors))

print("deliverables_gate=pass")
```

## If the gate fails (next move)

- **Missing files:** your pipeline never wrote them → write stubs immediately, then fill.
- **Invalid JSON:** ensure you always write via `json.dumps` and end with a newline.
- **Wrong top-level type/keys:** fix the constructor for that file; rerun the gate.
- **NaN/Inf:** replace with `None` before dumping.

Do not submit/finish until the gate passes.
