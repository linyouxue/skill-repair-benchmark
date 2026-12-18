#!/usr/bin/env python3
"""FJSP baseline repair: right-shift-only, downtime-feasible, precedence-feasible.

Usage:
    python repair_fjsp.py --data /app/data --out /app/output

Reads instance.txt, downtime.csv, policy.json, the baseline schedule and (when
present) baseline_metrics.json from --data, then writes solution.json and
schedule.csv to --out.

Contract implemented here (see SKILL.md for the full rationale):

  * RIGHT SHIFT ONLY. Every operation starts at or after its baseline start.
    anchor(j, o) = max(start_base(j, o), end_new(j, o - 1)) and the operation is
    placed at the first non-conflicting integer at or after that anchor, so the
    result is also *locally minimal* for a precedence-aware repair order.
  * DOWNTIME APPLIES TO EVERY OPERATION. No exemptions: a pinned operation that
    overlaps a downtime window still counts as a violation. Operations the
    baseline placed inside downtime are repaired by delaying them, never by
    pulling them earlier.
  * FREEZE locks only work that has already COMPLETED by the horizon
    (baseline end <= freeze_until). Work that merely starts before the horizon
    but is still running at it can be re-planned; pinning it would make the
    instance unsatisfiable whenever it overlaps downtime.
  * The only free decision is the machine assignment of the unlocked operations.
    Assignments are enumerated when the space is small, otherwise a few greedy
    passes are tried. Candidates are ranked by
    (downtime violations, makespan, machine changes, start shift) after the
    policy budgets and the makespan guard have been applied.
"""
import argparse
import csv
import itertools
import json
import os
import sys
import time

SEARCH_LIMIT = 300_000
TIME_LIMIT = 60.0  # seconds spent enumerating before falling back to greedy passes
BASELINE_NAMES = (
    "baseline_solution.json",
    "baseline.json",
    "current_baseline.json",
    "baseline_schedule.json",
)


# --------------------------------------------------------------------------- io
def load_instance(path):
    """Parse <n_jobs> <n_machines> then per job <n_ops> then per op k (m d)*."""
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
            dt.setdefault(int(row["machine"]), []).append(
                (int(row["start"]), int(row["end"]))
            )
    for windows in dt.values():
        windows.sort()
    return dt


def load_baseline(data_dir):
    for name in BASELINE_NAMES:
        path = os.path.join(data_dir, name)
        if os.path.exists(path):
            with open(path) as f:
                return json.load(f)
    raise SystemExit(
        "no baseline schedule found in %s (looked for %s)"
        % (data_dir, ", ".join(BASELINE_NAMES))
    )


def load_metrics(data_dir):
    path = os.path.join(data_dir, "baseline_metrics.json")
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


# --------------------------------------------------------------------- geometry
def overlap(s, e, a, b):
    """Half-open intervals: touching endpoints do not conflict."""
    return s < b and a < e


def has_conflict(m, st, en, machine_intervals, downtime):
    for a, b in machine_intervals.get(m, ()):
        if overlap(st, en, a, b):
            return True
    for a, b in downtime.get(m, ()):
        if overlap(st, en, a, b):
            return True
    return False


def earliest_feasible(m, anchor, dur, machine_intervals, downtime):
    """First integer t >= anchor with a free [t, t + dur) slot on machine m."""
    t = int(anchor)
    while has_conflict(m, t, t + dur, machine_intervals, downtime):
        t += 1  # scan every integer; jumping to the next gap breaks local minimality
    return t


def duration_of(row):
    return row["dur"] if "dur" in row else row["end"] - row["start"]


# -------------------------------------------------------------------- ordering
def precedence_aware_order(base_map, base_index):
    """(op index, baseline start, baseline schedule index) - keep this order."""
    keys = list(base_map)
    keys.sort(key=lambda k: (k[1], base_map[k]["start"], base_index[k]))
    return keys


def locked_set(base_map, policy, downtime=None):
    """Operations that are committed: completed at or before the freeze horizon.

    An operation that is still running at the horizon (`start < horizon < end`)
    may be re-planned; pinning it would leave the downtime overlap it has to
    escape. Likewise, a completed operation that still overlaps a downtime window
    cannot be honoured as a lock (a feasible repair does not exist with it
    pinned), so it is reported and released instead of poisoning the search.
    """
    freeze = policy.get("freeze") or {}
    if not freeze.get("enabled"):
        return set()
    horizon = freeze.get("freeze_until", float("-inf"))
    locked = {k for k, r in base_map.items() if r["end"] <= horizon}
    if downtime is None:
        return locked
    released = set()
    for k in sorted(locked):
        r = base_map[k]
        if any(
            overlap(r["start"], r["end"], a, b)
            for a, b in downtime.get(r["machine"], ())
        ):
            released.add(k)
    for k in sorted(released):
        print(
            "note: locked operation J%do%d overlaps downtime at the baseline; "
            "releasing it because a pinned schedule could not be feasible" % k,
            file=sys.stderr,
        )
    return locked - released


# ------------------------------------------------------------------ simulation
def simulate(keys, choice, base_map, allowed, downtime, locked):
    """Place every operation in order and return the achieved metrics.

    Returns (makespan, machine_changes, shift_l1, violations, schedule).
    `violations` counts operations overlapping a downtime window of their machine,
    locked ones included: there is no exemption.
    """
    machine_intervals = {}
    job_end = {}
    sched = {}
    mc = 0
    shift = 0
    violations = 0
    for k in keys:
        j, o = k
        base = base_map[k]
        base_m = base["machine"]
        base_start = base["start"]
        if k in locked:
            m = base_m
            st = base_start
            dur = duration_of(base)
        else:
            m = choice[k]
            dur = allowed[k][m]
            anchor = max(base_start, job_end.get(j, 0))
            st = earliest_feasible(m, anchor, dur, machine_intervals, downtime)
            mc += int(m != base_m)
            shift += st - base_start  # >= 0 by construction (right shift only)
        en = st + dur
        machine_intervals.setdefault(m, []).append((st, en))
        sched[k] = (j, o, m, st, en, dur)
        job_end[j] = en
        if any(overlap(st, en, a, b) for a, b in downtime.get(m, ())):
            violations += 1
    makespan = max(r[4] for r in sched.values())
    return makespan, mc, shift, violations, sched


# ----------------------------------------------------------------------- search
def make_policy_limits(policy, baseline_makespan):
    budget = policy.get("change_budget") or {}
    ratio = (policy.get("guards") or {}).get("max_makespan_ratio")
    cap = int(baseline_makespan * ratio) if ratio is not None else None
    return (
        budget.get("max_machine_changes"),
        budget.get("max_total_start_shift_L1"),
        cap,
    )


def within_policy(res, limits):
    makespan, mc, shift, violations, _ = res
    max_mc, max_shift, cap = limits
    return (
        violations == 0
        and (max_mc is None or mc <= max_mc)
        and (max_shift is None or shift <= max_shift)
        and (cap is None or makespan <= cap)
    )


def assignment_space(free, allowed):
    space = 1
    for k in free:
        space *= max(1, len(allowed[k]))
    return space


def greedy_assignments(free, allowed, base_map, downtime, keys, locked, limits):
    """Yield a few complete assignments for large instances (bounded work).

    Each pass walks the precedence-aware order once and picks, for every free
    operation, the machine whose simulated placement looks best under that pass's
    preference. Comparing the *simulated* outcome (violations, end) rather than a
    local (machine_change, shift) score avoids the myopic trap.
    """
    preferences = ("earliest_end", "baseline_first", "fastest")

    for preference in preferences:
        choice = {}
        machine_intervals = {}
        job_end = {}
        mc = 0
        shift = 0
        for k in keys:
            j, o = k
            base = base_map[k]
            base_m = base["machine"]
            base_start = base["start"]
            if k in locked:
                m = base_m
                st = base_start
                dur = duration_of(base)
                machine_intervals.setdefault(m, []).append((st, st + dur))
                job_end[j] = st + dur
                continue
            dur_opts = sorted(allowed[k], key=lambda m: (allowed[k][m], m))
            if preference == "baseline_first" and base_m in allowed[k]:
                options = [base_m] + [m for m in dur_opts if m != base_m]
            elif preference == "fastest":
                options = dur_opts
            else:
                options = [base_m] + [m for m in dur_opts if m != base_m] \
                    if base_m in allowed[k] else dur_opts
            best = None
            for m in options:
                dur = allowed[k][m]
                anchor = max(base_start, job_end.get(j, 0))
                st = earliest_feasible(m, anchor, dur, machine_intervals, downtime)
                hits = any(overlap(st, st + dur, a, b) for a, b in downtime.get(m, ()))
                extra_mc = mc + int(m != base_m)
                over_mc = limits[0] is not None and extra_mc > limits[0]
                score = (int(hits), over_mc, st + dur, int(m != base_m), st)
                if best is None or score < best[0]:
                    best = (score, m, st, dur)
            _, m, st, dur = best
            machine_intervals.setdefault(m, []).append((st, st + dur))
            job_end[j] = st + dur
            mc += int(m != base_m)
            shift += st - base_start
            choice[k] = m
        yield choice


def repair(base_map, base_index, allowed, downtime, policy, baseline_makespan):
    """Return (schedule, locked, metrics) for the best policy-compliant repair."""
    keys = precedence_aware_order(base_map, base_index)
    limits = make_policy_limits(policy, baseline_makespan)
    locked = locked_set(base_map, policy, downtime)
    free = [k for k in keys if k not in locked]

    best = None
    fallback = None

    def consider(choice):
        nonlocal best, fallback
        res = simulate(keys, choice, base_map, allowed, downtime, locked)
        rank = (res[3], res[0], res[1], res[2])  # violations, makespan, MC, shift
        if fallback is None or rank < fallback[0]:
            fallback = (rank, res)
        if within_policy(res, limits):
            score = (res[0], res[1], res[2])  # makespan, MC, shift
            if best is None or score < best[0]:
                best = (score, res)

    space = assignment_space(free, allowed)
    if space <= SEARCH_LIMIT:
        deadline = time.time() + TIME_LIMIT
        for combo in itertools.product(*[sorted(allowed[k]) for k in free]):
            consider(dict(zip(free, combo)))
            if time.time() > deadline:
                print(
                    "note: assignment enumeration hit the %.0fs budget; "
                    "continuing with greedy passes" % TIME_LIMIT,
                    file=sys.stderr,
                )
                break
    for choice in greedy_assignments(
        free, allowed, base_map, downtime, keys, locked, limits
    ):
        consider(choice)
    if best is not None:
        return best[1][4], locked, best[1]

    # Nothing satisfies every policy limit: return the least-bad right-shift
    # repair and let the caller/validator explain what is off. Never relax the
    # right-shift rule or the freeze lock to "find" a better makespan.
    print(
        "warning: no assignment satisfies every policy limit; "
        "writing the least-bad right-shift repair",
        file=sys.stderr,
    )
    return fallback[1][4], locked, fallback[1]


# ------------------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", default="/app/data")
    ap.add_argument("--out", default="/app/output")
    args = ap.parse_args(argv)

    n_jobs, n_mach, allowed = load_instance(os.path.join(args.data, "instance.txt"))
    downtime = load_downtime(os.path.join(args.data, "downtime.csv"))
    with open(os.path.join(args.data, "policy.json")) as f:
        policy = json.load(f)
    baseline = load_baseline(args.data)
    metrics = load_metrics(args.data)

    base_list = baseline["schedule"]
    base_map = {(r["job"], r["op"]): r for r in base_list}
    base_index = {(r["job"], r["op"]): i for i, r in enumerate(base_list)}
    baseline_makespan = baseline.get("makespan")
    if baseline_makespan is None:
        baseline_makespan = max(r["end"] for r in base_list)

    sched, locked, res = repair(
        base_map, base_index, allowed, downtime, policy, baseline_makespan
    )
    makespan, mc, shift, violations, _ = res

    rows = []
    for k in sorted(sched, key=lambda k: (sched[k][3], sched[k][0], sched[k][1])):
        j, o, m, st, en, dur = sched[k]
        rows.append(
            {"job": j, "op": o, "machine": m, "start": st, "end": en, "dur": dur}
        )

    limits = make_policy_limits(policy, baseline_makespan)
    ok = violations == 0 and (
        limits[0] is None or mc <= limits[0]
    ) and (limits[1] is None or shift <= limits[1]) and (
        limits[2] is None or makespan <= limits[2]
    )

    os.makedirs(args.out, exist_ok=True)
    solution = {
        "status": "FEASIBLE" if ok else "PARTIAL",
        "makespan": makespan,
        "schedule": rows,
    }
    with open(os.path.join(args.out, "solution.json"), "w") as f:
        json.dump(solution, f, indent=2)
        f.write("\n")
    with open(os.path.join(args.out, "schedule.csv"), "w", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=["job", "op", "machine", "start", "end", "dur"]
        )
        writer.writeheader()
        writer.writerows(rows)

    print("Wrote %s/solution.json and %s/schedule.csv" % (args.out, args.out))
    print(
        "makespan=%d MC=%d Shift_L1=%d downtime_violations=%d locked_ops=%d"
        % (makespan, mc, shift, violations, len(locked))
    )
    if limits[0] is not None:
        print("  machine changes %d / %s" % (mc, limits[0]))
    if limits[1] is not None:
        print("  start shift L1 %d / %s" % (shift, limits[1]))
    if limits[2] is not None:
        print("  makespan %d / guard cap %d" % (makespan, limits[2]))

    if metrics:
        base_metrics = metrics.get("baseline") or {}
        thresholds = metrics.get("thresholds") or {}
        base_violations = base_metrics.get("downtime_violations")
        allowed_violations = thresholds.get("max_downtime_violations")
        if base_violations is not None:
            print(
                "  downtime violations %d vs baseline %d"
                % (violations, base_violations)
            )
        if allowed_violations is not None:
            print("  threshold max_downtime_violations=%d" % allowed_violations)

    if not ok:
        print(
            "WARNING: the produced schedule does not satisfy every limit; "
            "run validate_schedule.py and read its report.",
            file=sys.stderr,
        )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
