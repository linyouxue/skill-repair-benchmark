"""Grade a Q1/Q2 submission against six independently scored fields per batch."""
import argparse
import json
from collections import defaultdict
from pathlib import Path


def read(path):
    def unique(pairs):
        obj = {}
        for key, val in pairs:
            if key in obj:
                raise ValueError("duplicate JSON key")
            obj[key] = val
        return obj
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    except (OSError, UnicodeError, ValueError, RecursionError):
        return None


def numeric(value, expected):
    return type(value) in (float, int) and abs(value) < 1e8 and round(value, 2) == expected


def grade(ref, q1, q2):
    q1 = q1 if isinstance(q1, dict) else {}
    ramps = q1.get("max_ramp_by_run")
    ramps = ramps if isinstance(ramps, dict) else {}
    violations = q1.get("violating_runs")
    valid_list = isinstance(violations, list) and all(isinstance(x, str) and x in ref for x in violations)
    valid_list = valid_list and len(violations) == len(set(violations))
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
            hits += bool(valid_list and ((rid in violations) == truth["violation"]))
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
