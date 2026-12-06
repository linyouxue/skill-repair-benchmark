# Reflow profile compliance: end-to-end solve + completion validation

Use this chapter when the task requires writing multiple structured outputs (e.g., `q01.json`…`qNN.json`) from reflow handbook rules plus run-level computations.

Skip when the task is only asking for narrative guidance and no file-based deliverable contract exists.

## Procedure: compute all answers in one pass, then validate

Key idea: build a single deterministic program that (1) loads all inputs, (2) computes all requested metrics, (3) writes every required output file, and (4) re-opens and validates each output for parse + coverage invariants.

```python
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import math


@dataclass
class DeliverableSpec:
    name: str
    required_ids: list[str]


def safe_num(x):
    if x is None:
        return None
    xf = float(x)
    if math.isnan(xf) or math.isinf(xf):
        return None
    return float(round(xf, 2))


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def validate_json(path: Path):
    if not path.is_file() or path.stat().st_size == 0:
        raise FileNotFoundError(f"missing/empty output: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def validate_coverage(records: list[dict], required_ids: list[str], id_field: str) -> None:
    seen = {str(r[id_field]) for r in records if id_field in r}
    missing = [rid for rid in required_ids if str(rid) not in seen]
    if missing:
        raise AssertionError(f"missing {len(missing)} IDs: {missing[:5]}")


def solve(data_dir: Path, out_dir: Path, specs: list[DeliverableSpec]) -> None:
    # 1) Load all inputs once (CSV/PDF-derived config)
    # 2) Compute all answers (placeholders here)
    outputs = {spec.name: [] for spec in specs}

    # 3) Write all outputs
    for spec in specs:
        write_json(out_dir / spec.name, outputs[spec.name])

    # 4) Re-open and validate parse + coverage
    for spec in specs:
        obj = validate_json(out_dir / spec.name)
        # branch: list-of-records vs dict outputs
        if isinstance(obj, list):
            validate_coverage(obj, spec.required_ids, id_field="run_id")
        elif isinstance(obj, dict) and "records" in obj and isinstance(obj["records"], list):
            validate_coverage(obj["records"], spec.required_ids, id_field="run_id")
        else:
            # if schema differs, you must add a schema-specific validator
            raise TypeError(f"unexpected schema for {spec.name}: {type(obj)}")


if __name__ == "__main__":
    DATA = Path("/app/data")
    OUT = Path("/app/output")

    required_run_ids = ["..."]  # fill from visible input table

    specs = [
        DeliverableSpec(name="q01.json", required_ids=required_run_ids),
        DeliverableSpec(name="q02.json", required_ids=required_run_ids),
    ]

    solve(DATA, OUT, specs)
    print("deliverables written and validated")
```

## Runtime branches (what to do when validation fails)

### Branch A — parse failure / missing output

If `validate_json` fails (missing/empty/invalid JSON):
1. Re-run the program after ensuring the output directory exists and your write path matches the required filenames.
2. Add logging right before each write to confirm the object is non-empty and serializable.

### Branch B — coverage failure

If `validate_coverage` fails (missing IDs):
1. Re-check join keys and dtype normalization (often `run_id` should be string everywhere).
2. Compute `missing` IDs and trace them back to the input tables: confirm each has thermocouple/MES rows, and decide whether the schema requires emitting a null record vs dropping.
3. Re-run end-to-end and re-validate.

## Verification step

After the program runs, execute a second independent verification that only reads outputs:

```python
from pathlib import Path
import json

out_dir = Path("/app/output")
paths = sorted(out_dir.glob("q*.json"))
assert paths, "no outputs produced"

for p in paths:
    with p.open("r", encoding="utf-8") as f:
        json.load(f)

print("all q*.json parse; next verify per-question schema/coverage")
```

If this verification fails, do **not** proceed to further computation; fix file naming/serialization first, then re-run the end-to-end solve.
