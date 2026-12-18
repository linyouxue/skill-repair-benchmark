#!/usr/bin/env python3
"""Validate a repaired FJSP schedule against the instance, baseline and policy.

Usage:
    python validate_schedule.py --data /app/data --solution /app/output/solution.json \
        [--csv /app/output/schedule.csv]

Exit code 0 when the schedule is a valid right-shift repair: complete, unique,
machine/duration consistent with the instance, precedence-feasible, capacity-
feasible, downtime-free for *every* operation, right-shifted against the baseline,
respecting the freeze lock, the change budgets, the makespan guard and the
declared downtime-metric thresholds, locally minimal in precedence-aware order,
with solution.json and schedule.csv carrying the same data.

Only the supplied data files and the produced outputs are read; nothing here is
instance specific.
"""
import argparse
import csv
import json
import os
import sys

BASELINE_NAMES = (
    "baseline_solution.json",
    "baseline.json",
    "current_baseline.json",
    "baseline_schedule.json",
)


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
    raise SystemExit("no baseline schedule found in %s" % data_dir)


def load_metrics(data_dir):
    path = os.path.join(data_dir, "baseline_metrics.json")
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def overlap(s, e, a, b):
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
    t = int(anchor)
    while has_conflict(m, t, t + dur, machine_intervals, downtime):
        t += 1
    return t


def locked_set(base_map, policy, downtime=None):
    """Operations committed at the freeze horizon: baseline end <= freeze_until.

    An operation still running at the horizon is re-plannable. A completed
    operation that overlaps a downtime window cannot be honoured as a lock (no
    feasible repair exists with it pinned), so it is reported and skipped.
    """
    freeze = policy.get("freeze") or {}
    if not freeze.get("enabled"):
        return set()
    horizon = freeze.get("freeze_until", float("-inf"))
    locked = {k for k, r in base_map.items() if r["end"] <= horizon}
    if downtime is None:
        return locked
    kept = set()
    for k in sorted(locked):
        r = base_map[k]
        if any(
            overlap(r["start"], r["end"], a, b)
            for a, b in downtime.get(r["machine"], ())
        ):
            print(
                "note: locked J%do%d overlaps downtime at the baseline; "
                "not enforcing its lock" % k,
                file=sys.stderr,
            )
        else:
            kept.add(k)
    return kept


def validate(data_dir, solution_path, csv_path):
    _, _, allowed = load_instance(os.path.join(data_dir, "instance.txt"))
    downtime = load_downtime(os.path.join(data_dir, "downtime.csv"))
    with open(os.path.join(data_dir, "policy.json")) as f:
        policy = json.load(f)
    baseline = load_baseline(data_dir)
    metrics = load_metrics(data_dir)
    with open(solution_path) as f:
        sol = json.load(f)

    base_map = {(r["job"], r["op"]): r for r in baseline["schedule"]}
    base_index = {(r["job"], r["op"]): i for i, r in enumerate(baseline["schedule"])}
    rows = sol.get("schedule") or []
    errors = []

    # ---------------------------------------------------------- completeness
    cur = {}
    for r in rows:
        k = (r["job"], r["op"])
        if k in cur:
            errors.append("duplicate operation J%do%d" % k)
            continue
        cur[k] = r
        if r["end"] - r["start"] != r["dur"]:
            errors.append(
                "J%do%d: dur %d != end-start %d"
                % (k[0], k[1], r["dur"], r["end"] - r["start"])
            )
        if k not in allowed:
            errors.append("J%do%d: not in the instance" % k)
        elif r["machine"] not in allowed[k]:
            errors.append(
                "J%do%d: machine %d not allowed" % (k[0], k[1], r["machine"])
            )
        elif allowed[k][r["machine"]] != r["dur"]:
            errors.append(
                "J%do%d: dur %d != instance duration %d on machine %d"
                % (k[0], k[1], r["dur"], allowed[k][r["machine"]], r["machine"])
            )
        if k not in base_map:
            errors.append("J%do%d: not in the baseline" % k)

    missing = set(allowed) - set(cur)
    if missing:
        errors.append("missing operations: %s" % sorted(missing))
    extra = set(cur) - set(allowed)
    if extra:
        errors.append("unexpected operations: %s" % sorted(extra))

    # ------------------------------------------------------------ precedence
    for (j, o) in allowed:
        nxt = (j, o + 1)
        if nxt in allowed and (j, o) in cur and nxt in cur:
            if cur[(j, o)]["end"] > cur[nxt]["start"]:
                errors.append(
                    "precedence: J%do%d end %d > J%do%d start %d"
                    % (j, o, cur[(j, o)]["end"], j, o + 1, cur[nxt]["start"])
                )

    # -------------------------------------------------------------- capacity
    per_m = {}
    for k, r in cur.items():
        per_m.setdefault(r["machine"], []).append((r["start"], r["end"], k))
    for m, intervals in per_m.items():
        intervals.sort()
        for a in range(len(intervals)):
            for b in range(a + 1, len(intervals)):
                if overlap(intervals[a][0], intervals[a][1], intervals[b][0], intervals[b][1]):
                    errors.append(
                        "machine %d overlap: J%do%d %s vs J%do%d %s"
                        % (m, intervals[a][2][0], intervals[a][2][1],
                           intervals[a][0:2], intervals[b][2][0],
                           intervals[b][2][1], intervals[b][0:2])
                    )

    # ----------------------------------------------- downtime for every row
    for k, r in cur.items():
        for a, b in downtime.get(r["machine"], ()):
            if overlap(r["start"], r["end"], a, b):
                errors.append(
                    "J%do%d: downtime overlap [%d,%d) vs [%d,%d) on machine %d"
                    % (k[0], k[1], r["start"], r["end"], a, b, r["machine"])
                )

    # ------------------------------------------------------------ right shift
    for k, r in cur.items():
        base = base_map.get(k)
        if base is not None and r["start"] < base["start"]:
            errors.append(
                "J%do%d: right-shift violated, start %d < baseline start %d"
                % (k[0], k[1], r["start"], base["start"])
            )

    # ----------------------------------------------------------------- freeze
    locked = locked_set(base_map, policy, downtime)
    lock_fields = (policy.get("freeze") or {}).get(
        "lock_fields", ["machine", "start", "end"]
    )
    for k in sorted(locked):
        r = cur.get(k)
        base = base_map[k]
        if r is None:
            errors.append("locked J%do%d missing from the solution" % k)
            continue
        for field in lock_fields:
            if field in ("machine", "start", "end") and r[field] != base[field]:
                errors.append(
                    "locked J%do%d: %s changed from %s to %s"
                    % (k[0], k[1], field, base[field], r[field])
                )

    # ------------------------------------------------------------ local order
    order = sorted(base_map, key=lambda k: (k[1], base_map[k]["start"], base_index[k]))
    machine_intervals = {}
    job_end = {}
    for k in order:
        r = cur.get(k)
        if r is None:
            continue
        j = k[0]
        base = base_map[k]
        if (
            k in locked
            and r["machine"] == base["machine"]
            and r["start"] == base["start"]
            and r["end"] == base["end"]
        ):
            machine_intervals.setdefault(r["machine"], []).append((r["start"], r["end"]))
            job_end[j] = r["end"]
            continue
        anchor = max(base["start"], job_end.get(j, 0))
        expected = earliest_feasible(
            r["machine"], anchor, r["dur"], machine_intervals, downtime
        )
        if r["start"] != expected:
            errors.append(
                "J%do%d: not locally minimal, start %d != earliest feasible %d "
                "(anchor %d on machine %d)"
                % (k[0], k[1], r["start"], expected, anchor, r["machine"])
            )
        machine_intervals.setdefault(r["machine"], []).append((r["start"], r["end"]))
        job_end[j] = r["end"]

    # ---------------------------------------------------------------- budgets
    mc = 0
    shift = 0
    for k, r in cur.items():
        base = base_map.get(k)
        if base is None:
            continue
        mc += int(r["machine"] != base["machine"])
        shift += abs(r["start"] - base["start"])
    budget = policy.get("change_budget") or {}
    if "max_machine_changes" in budget and mc > budget["max_machine_changes"]:
        errors.append(
            "machine changes %d > budget %d" % (mc, budget["max_machine_changes"])
        )
    if (
        "max_total_start_shift_L1" in budget
        and shift > budget["max_total_start_shift_L1"]
    ):
        errors.append(
            "start shift L1 %d > budget %d"
            % (shift, budget["max_total_start_shift_L1"])
        )

    # --------------------------------------------------- makespan and metrics
    makespan = max((r["end"] for r in rows), default=0)
    if sol.get("makespan") != makespan:
        errors.append("makespan %r != max(end) %d" % (sol.get("makespan"), makespan))
    ratio = (policy.get("guards") or {}).get("max_makespan_ratio")
    if ratio is not None:
        cap = int(baseline["makespan"] * ratio)
        if makespan > cap:
            errors.append("makespan %d > guard cap %d" % (makespan, cap))

    violations = 0
    for k, r in cur.items():
        if any(
            overlap(r["start"], r["end"], a, b)
            for a, b in downtime.get(r["machine"], ())
        ):
            violations += 1
    if metrics:
        thresholds = metrics.get("thresholds") or {}
        max_violations = thresholds.get("max_downtime_violations")
        if max_violations is not None and violations > max_violations:
            errors.append(
                "downtime violations %d > threshold %d"
                % (violations, max_violations)
            )
        base_metrics = metrics.get("baseline") or {}
        base_violations = base_metrics.get("downtime_violations")
        if (
            base_violations is not None
            and violations >= base_violations
            and base_violations > 0
        ):
            errors.append(
                "downtime metric not improved: %d vs baseline %d"
                % (violations, base_violations)
            )

    # ------------------------------------------------------------ csv equality
    csv_rows = None
    try:
        with open(csv_path) as f:
            csv_rows = list(csv.DictReader(f))
    except FileNotFoundError:
        errors.append("schedule csv not found: %s" % csv_path)
    if csv_rows is not None:
        required = {"job", "op", "machine", "start", "end", "dur"}
        if csv_rows:
            missing_cols = required - set(csv_rows[0].keys())
            if missing_cols:
                errors.append("csv missing columns: %s" % sorted(missing_cols))
        else:
            errors.append("csv has no data rows")
        if len(csv_rows) != len(rows):
            errors.append(
                "csv has %d rows, solution.json has %d" % (len(csv_rows), len(rows))
            )
        else:
            def key_of(row):
                return (int(row["job"]), int(row["op"]))

            try:
                csv_map = {key_of(r): r for r in csv_rows}
            except (KeyError, ValueError):
                csv_map = {}
                errors.append("csv rows are not parseable as job/op/machine/start/end/dur")
            if len(csv_map) == len(csv_rows) and csv_map:
                for r in rows:
                    k = (r["job"], r["op"])
                    c = csv_map.get(k)
                    if c is None:
                        errors.append("csv missing J%do%d" % k)
                        continue
                    for field in ("machine", "start", "end", "dur"):
                        try:
                            value = int(c[field])
                        except (KeyError, ValueError):
                            errors.append("csv J%do%d: bad %s" % (k[0], k[1], field))
                            break
                        if value != int(r[field]):
                            errors.append(
                                "csv/json mismatch for J%do%d field %s: %r vs %r"
                                % (k[0], k[1], field, value, r[field])
                            )
                            break

    if errors:
        print("INFEASIBLE / INVALID (%d issue(s)):" % len(errors))
        for e in errors:
            print("  -", e)
        return 1

    print(
        "OK: feasible right-shift repair. makespan=%d MC=%d Shift_L1=%d "
        "downtime_violations=%d locked_ops=%d"
        % (makespan, mc, shift, violations, len(locked))
    )
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", default="/app/data")
    ap.add_argument("--solution", default="/app/output/solution.json")
    ap.add_argument("--csv", default="/app/output/schedule.csv")
    args = ap.parse_args(argv)
    return validate(args.data, args.solution, args.csv)


if __name__ == "__main__":
    sys.exit(main())
