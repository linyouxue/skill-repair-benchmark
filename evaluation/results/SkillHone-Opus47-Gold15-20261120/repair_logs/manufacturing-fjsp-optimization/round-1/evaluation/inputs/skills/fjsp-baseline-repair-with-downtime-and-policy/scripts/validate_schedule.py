#!/usr/bin/env python3
"""Validate a repaired FJSP schedule against the instance, baseline and policy.

Usage:
    python validate_schedule.py --data /app/data --solution /app/output/solution.json \
        [--csv /app/output/schedule.csv]

Exit code 0 if the schedule is feasible and satisfies the policy; non-zero otherwise,
with a readable list of violations. This is a general checker: it reads only the
provided instance / downtime / policy / baseline files and the produced solution.
"""
import argparse
import csv
import json
import sys


def load_instance(path):
    toks = open(path).read().split()
    it = iter(toks)
    n_jobs = int(next(it))
    n_mach = int(next(it))
    allowed = {}
    for j in range(n_jobs):
        n_ops = int(next(it))
        for o in range(n_ops):
            k = int(next(it))
            alts = {}
            for _ in range(k):
                m = int(next(it))
                d = int(next(it))
                alts[m] = d
            allowed[(j, o)] = alts
    return n_jobs, n_mach, allowed


def load_downtime(path):
    dt = {}
    with open(path) as f:
        for row in csv.DictReader(f):
            dt.setdefault(int(row["machine"]), []).append((int(row["start"]), int(row["end"])))
    for m in dt:
        dt[m].sort()
    return dt


def overlap(s, e, a, b):
    return s < b and a < e


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/app/data")
    ap.add_argument("--solution", default="/app/output/solution.json")
    ap.add_argument("--csv", default="/app/output/schedule.csv")
    args = ap.parse_args()

    n_jobs, n_mach, allowed = load_instance(f"{args.data}/instance.txt")
    downtime = load_downtime(f"{args.data}/downtime.csv")
    policy = json.load(open(f"{args.data}/policy.json"))
    baseline = json.load(open(f"{args.data}/baseline_solution.json"))
    sol = json.load(open(args.solution))

    base_map = {(r["job"], r["op"]): r for r in baseline["schedule"]}
    rows = sol["schedule"]
    errors = []

    # Build row map and check completeness / durations.
    cur = {}
    for r in rows:
        k = (r["job"], r["op"])
        if k in cur:
            errors.append(f"duplicate operation {k}")
        cur[k] = r
        if r["end"] - r["start"] != r["dur"]:
            errors.append(f"{k}: dur {r['dur']} != end-start {r['end'] - r['start']}")
        if k not in allowed:
            errors.append(f"{k}: not in instance")
        elif r["machine"] not in allowed[k]:
            errors.append(f"{k}: machine {r['machine']} not allowed")
        elif allowed[k][r["machine"]] != r["dur"]:
            errors.append(f"{k}: dur {r['dur']} != allowed duration {allowed[k][r['machine']]}")

    missing = set(allowed) - set(cur)
    if missing:
        errors.append(f"missing operations: {sorted(missing)}")

    # Precedence.
    for (j, o) in allowed:
        if (j, o + 1) in allowed and (j, o) in cur and (j, o + 1) in cur:
            if cur[(j, o)]["end"] > cur[(j, o + 1)]["start"]:
                errors.append(
                    f"precedence: J{j}o{o} end {cur[(j,o)]['end']} > J{j}o{o+1} start "
                    f"{cur[(j,o+1)]['start']}"
                )

    # Freeze.
    freeze = policy.get("freeze", {})
    frozen = set()
    if freeze.get("enabled"):
        horizon = freeze.get("freeze_until", float("-inf"))
        for k, br in base_map.items():
            if br["start"] < horizon:
                frozen.add(k)
                r = cur.get(k)
                if r is None:
                    errors.append(f"frozen {k} missing")
                    continue
                for field in freeze.get("lock_fields", ["machine", "start", "end"]):
                    if field == "machine" and r["machine"] != br["machine"]:
                        errors.append(f"frozen {k}: machine changed")
                    if field == "start" and r["start"] != br["start"]:
                        errors.append(f"frozen {k}: start changed")
                    if field == "end" and r["end"] != br["end"]:
                        errors.append(f"frozen {k}: end changed")

    # Machine capacity.
    per_m = {}
    for k, r in cur.items():
        per_m.setdefault(r["machine"], []).append((r["start"], r["end"], k))
    for m, intervals in per_m.items():
        intervals.sort()
        for a in range(len(intervals)):
            for b in range(a + 1, len(intervals)):
                if overlap(intervals[a][0], intervals[a][1], intervals[b][0], intervals[b][1]):
                    errors.append(f"machine {m} overlap: {intervals[a][2]} vs {intervals[b][2]}")

    # Downtime (frozen operations exempt).
    for k, r in cur.items():
        if k in frozen:
            continue
        for a, b in downtime.get(r["machine"], []):
            if overlap(r["start"], r["end"], a, b):
                errors.append(f"{k}: downtime overlap [{r['start']},{r['end']}] vs [{a},{b}] on m{r['machine']}")

    # Budgets.
    mc = sum(1 for k, r in cur.items() if k in base_map and r["machine"] != base_map[k]["machine"])
    shift = sum(abs(r["start"] - base_map[k]["start"]) for k, r in cur.items() if k in base_map)
    cb = policy.get("change_budget", {})
    if "max_machine_changes" in cb and mc > cb["max_machine_changes"]:
        errors.append(f"MC {mc} > budget {cb['max_machine_changes']}")
    if "max_total_start_shift_L1" in cb and shift > cb["max_total_start_shift_L1"]:
        errors.append(f"Shift_L1 {shift} > budget {cb['max_total_start_shift_L1']}")

    # Makespan consistency + guard.
    makespan = max(r["end"] for r in rows) if rows else 0
    if sol.get("makespan") != makespan:
        errors.append(f"makespan {sol.get('makespan')} != max(end) {makespan}")
    ratio = policy.get("guards", {}).get("max_makespan_ratio")
    if ratio is not None:
        cap = int(baseline["makespan"] * ratio)
        if makespan > cap:
            errors.append(f"makespan {makespan} > guard cap {cap}")

    # CSV equality.
    try:
        with open(args.csv) as f:
            csv_rows = list(csv.DictReader(f))
        if len(csv_rows) != len(rows):
            errors.append(f"csv has {len(csv_rows)} rows, json has {len(rows)}")
        else:
            for jr, cr in zip(rows, csv_rows):
                for field in ("job", "op", "machine", "start", "end", "dur"):
                    if int(cr[field]) != int(jr[field]):
                        errors.append(f"csv/json mismatch at field {field}: {cr} vs {jr}")
                        break
    except FileNotFoundError:
        errors.append(f"csv not found: {args.csv}")

    if errors:
        print(f"INFEASIBLE / INVALID ({len(errors)} issue(s)):")
        for e in errors:
            print("  -", e)
        return 1

    print(f"OK: feasible. makespan={makespan} MC={mc} Shift_L1={shift} frozen_ops={len(frozen)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
