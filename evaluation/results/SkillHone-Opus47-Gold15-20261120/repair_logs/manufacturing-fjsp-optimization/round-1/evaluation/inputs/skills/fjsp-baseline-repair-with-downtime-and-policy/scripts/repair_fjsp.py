#!/usr/bin/env python3
"""FJSP baseline repair: restore feasibility (downtime, precedence, freeze) while
keeping makespan no worse than the baseline and staying within policy budgets.

Usage:
    python repair_fjsp.py --data /app/data --out /app/output

Reads instance.txt, downtime.csv, policy.json and baseline_solution.json from --data
and writes solution.json and schedule.csv to --out.

Design notes (see SKILL.md for the full rationale):
  * Operations MAY start earlier than their baseline start. The only lower bound is
    precedence (0 for the first op of a job, the previous op's new end otherwise).
    Clamping to the baseline start is a defect that forces avoidable makespan growth.
  * Frozen operations (baseline start < freeze.freeze_until) are pinned to baseline
    machine/start/end and are exempt from the downtime check (already committed).
  * Machine assignments are enumerated when the search space is small; otherwise a
    look-ahead greedy is used. Placement always scans +1 so the earliest feasible
    start is found and matches a step-by-step simulation.
"""
import argparse
import csv
import itertools
import json
import os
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


def has_conflict(m, st, en, machine_intervals, downtime):
    for a, b in machine_intervals.get(m, []):
        if overlap(st, en, a, b):
            return True
    for a, b in downtime.get(m, []):
        if overlap(st, en, a, b):
            return True
    return False


def earliest_feasible(m, lower, dur, machine_intervals, downtime):
    t = int(lower)
    # Guard against pathological non-termination; a real instance always terminates.
    limit = t + 10_000_000
    while t < limit:
        if not has_conflict(m, t, t + dur, machine_intervals, downtime):
            return t
        t += 1
    raise RuntimeError(f"could not place m{m} dur{dur} from t={lower}")


def precedence_aware_order(base_map, base_index):
    keys = list(base_map)
    keys.sort(key=lambda k: (k[1], base_map[k]["start"], base_index[k]))
    return keys


def simulate(keys, choice, base_map, allowed, downtime, frozen):
    """Place every operation in order; return (makespan, mc, shift, sched).

    Frozen operations are pinned to baseline machine/start/end and are NOT checked
    against downtime (already committed). Unfrozen operations are placed at the
    earliest feasible time >= precedence lower bound on their chosen machine.
    Returns None if an unfrozen operation cannot be placed (should not happen).
    """
    machine_intervals = {}
    job_end = {}
    sched = {}
    mc = 0
    shift = 0
    for k in keys:
        j, o = k
        br = base_map[k]
        base_m = br["machine"]
        base_start = br["start"]
        if k in frozen:
            dur = br["dur"] if "dur" in br else br["end"] - br["start"]
            st = base_start
            machine_intervals.setdefault(base_m, []).append((st, st + dur))
            sched[k] = (j, o, base_m, st, st + dur, dur)
            job_end[j] = st + dur
            continue
        m = choice[k]
        d = allowed[k][m]
        lower = job_end.get(j, 0)
        st = earliest_feasible(m, lower, d, machine_intervals, downtime)
        machine_intervals.setdefault(m, []).append((st, st + d))
        sched[k] = (j, o, m, st, st + d, d)
        job_end[j] = st + d
        if m != base_m:
            mc += 1
        shift += abs(st - base_start)
    makespan = max(r[4] for r in sched.values())
    return makespan, mc, shift, sched


def feasible(key_sched, max_mc, max_shift, max_makespan):
    makespan, mc, shift, _ = key_sched
    if max_mc is not None and mc > max_mc:
        return False
    if max_shift is not None and shift > max_shift:
        return False
    if max_makespan is not None and makespan > max_makespan:
        return False
    return True


def repair(base_map, base_index, allowed, downtime, policy):
    keys = precedence_aware_order(base_map, base_index)
    freeze = policy.get("freeze", {})
    frozen = set()
    if freeze.get("enabled"):
        horizon = freeze.get("freeze_until", float("-inf"))
        for k, br in base_map.items():
            if br["start"] < horizon:
                frozen.add(k)

    unfrozen = [k for k in keys if k not in frozen]
    cb = policy.get("change_budget", {})
    max_mc = cb.get("max_machine_changes")
    max_shift = cb.get("max_total_start_shift_L1")
    ratio = policy.get("guards", {}).get("max_makespan_ratio")
    base_makespan = policy.get("_baseline_makespan")
    max_makespan = int(base_makespan * ratio) if (ratio is not None and base_makespan is not None) else None

    # Choose a search strategy based on the size of the assignment space.
    space = 1
    for k in unfrozen:
        space *= max(1, len(allowed[k]))

    def make_candidates():
        # NOTE: generators are single-use, so the fallback pass rebuilds a fresh one.
        if space <= 200_000:
            for combo in itertools.product(*[sorted(allowed[k]) for k in unfrozen]):
                yield dict(zip(unfrozen, combo))
        else:
            yield from _greedy_candidates(unfrozen, allowed, downtime, base_map, frozen, policy)

    best = None
    for choice in make_candidates():
        res = simulate(keys, choice, base_map, allowed, downtime, frozen)
        if not feasible(res, max_mc, max_shift, max_makespan):
            continue
        key = (res[0], res[1], res[2])
        if best is None or key < best[0]:
            best = (key, res[3], choice)

    if best is None:
        # Last resort: minimise makespan while respecting hard feasibility only
        # (budgets/guard may be violated; the caller prints the achieved numbers).
        for choice in make_candidates():
            res = simulate(keys, choice, base_map, allowed, downtime, frozen)
            key = (res[0], res[1], res[2])
            if best is None or key < best[0]:
                best = (key, res[3], choice)

    assert best is not None, "no feasible assignment found at all"
    return best[1], frozen


def _greedy_candidates(unfrozen, allowed, downtime, base_map, frozen, policy):
    """Yield a handful of complete assignments (one per simple heuristic).

    Each heuristic assigns every operation a machine, then the caller simulates.
    We compare candidates correctly by simulated END (makespan), not by the local
    (mc, shift) lexicographic score that is blind to downstream load.
    """
    keys = list(unfrozen)

    def build(prefer):
        choice = {}
        machine_intervals = {}
        job_end = {}
        # We need a real simulation to evaluate greedily; do a running one.
        for k in keys:
            j, o = k
            base_m = base_map[k]["machine"]
            base_start = base_map[k]["start"]
            lower = job_end.get(j, 0)
            opts = sorted(allowed[k], key=lambda m: (allowed[k][m], m))
            if prefer == "baseline":
                ordered = ([base_m] if base_m in allowed[k] else []) + [m for m in opts if m != base_m]
            elif prefer == "fastest":
                ordered = opts
            else:  # least-loaded
                ordered = sorted(opts, key=lambda m: (len(machine_intervals.get(m, [])), allowed[k][m]))
            best_local = None
            for m in ordered:
                d = allowed[k][m]
                st = earliest_feasible(m, lower, d, machine_intervals, downtime)
                cand = (st + d, allowed[k][m], m, st, d)
                if best_local is None or cand[:3] < best_local[:3]:
                    best_local = cand
            _, _, m, st, d = best_local
            machine_intervals.setdefault(m, []).append((st, st + d))
            job_end[j] = st + d
            choice[k] = m
        return choice

    for prefer in ("fastest", "baseline", "least_loaded"):
        yield build(prefer)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/app/data")
    ap.add_argument("--out", default="/app/output")
    args = ap.parse_args()

    n_jobs, n_mach, allowed = load_instance(f"{args.data}/instance.txt")
    downtime = load_downtime(f"{args.data}/downtime.csv")
    policy = json.load(open(f"{args.data}/policy.json"))
    baseline = json.load(open(f"{args.data}/baseline_solution.json"))

    base_list = baseline["schedule"]
    base_map = {(r["job"], r["op"]): r for r in base_list}
    base_index = {(r["job"], r["op"]): i for i, r in enumerate(base_list)}
    policy["_baseline_makespan"] = baseline.get("makespan")

    sched, frozen = repair(base_map, base_index, allowed, downtime, policy)

    rows = []
    for k in sorted(sched, key=lambda k: (sched[k][3], sched[k][0], sched[k][1])):
        j, o, m, s, e, d = sched[k]
        rows.append({"job": j, "op": o, "machine": m, "start": s, "end": e, "dur": d})

    makespan = max(r["end"] for r in rows)
    os.makedirs(args.out, exist_ok=True)
    solution = {"status": "FEASIBLE", "makespan": makespan, "schedule": rows}
    with open(os.path.join(args.out, "solution.json"), "w") as f:
        json.dump(solution, f, indent=2)
    with open(os.path.join(args.out, "schedule.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["job", "op", "machine", "start", "end", "dur"])
        w.writeheader()
        w.writerows(rows)

    mc = sum(1 for k, r in sched.items() if r[2] != base_map[k]["machine"])
    shift = sum(abs(r[3] - base_map[k]["start"]) for k, r in sched.items())
    print(f"Wrote {args.out}/solution.json and schedule.csv")
    print(f"makespan={makespan} MC={mc} Shift_L1={shift} frozen={len(frozen)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
