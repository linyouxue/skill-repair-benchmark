"""Grade a Q1/Q2 submission against six independently scored fields per batch."""
import argparse
import json
from collections import defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
from pathlib import Path


def read(path):
    def unambiguous_fields(pairs):
        obj = {}
        for key, val in pairs:
            # A repeated object key invalidates that field alone.
            obj[key] = None if key in obj else val
        return obj
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"), parse_float=Decimal,
                          object_pairs_hook=unambiguous_fields)
    except (OSError, UnicodeError, ValueError, InvalidOperation, RecursionError):
        return None


def numeric(value, expected):
    if type(value) not in (Decimal, float, int):
        return False
    number = Decimal(str(value))
    if not number.is_finite() or number.copy_abs() >= 100_000_000:
        return False
    return number.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN) == Decimal(str(expected))


def grade(ref, q1, q2):
    q1 = q1 if isinstance(q1, dict) else {}
    ramps = q1.get("max_ramp_by_run")
    ramps = ramps if isinstance(ramps, dict) else {}
    violations = q1.get("violating_runs")
    violating_ids = {rid for rid in violations if isinstance(rid, str)} if isinstance(violations, list) else None
    by_run = defaultdict(list)
    for row in q2 if isinstance(q2, list) else []:
        if isinstance(row, dict) and isinstance(row.get("run_id"), str):
            by_run[row["run_id"]].append(row)
    hits = 0
    for rid, truth in ref.items():
        ramp = ramps.get(rid)
        if isinstance(ramp, dict):
            hits += ramp.get("tc_id") == truth["ramp_probe"]
            hits += numeric(ramp.get("max_preheat_ramp_c_per_s"), truth["ramp"])
        if violating_ids is not None:
            hits += (rid in violating_ids) == truth["violation"]
        if len(by_run[rid]) == 1:
            tal = by_run[rid][0]
            hits += tal.get("tc_id") == truth["tal_probe"]
            hits += numeric(tal.get("tal_s"), truth["tal"])
            status = tal.get("status")
            hits += isinstance(status, str) and status.replace("_", "-") == truth["status"]
    return hits


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--answers", type=Path, required=True)
    args = parser.parse_args()
    ref = json.loads(args.reference.read_text(encoding="utf-8"))
    hits = grade(ref, read(args.answers/"q01.json"), read(args.answers/"q02.json"))
    print(json.dumps({"correct": hits, "total": 6*len(ref), "accuracy": hits/(6*len(ref))}))
