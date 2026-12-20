---
name: fjsp-baseline-repair-with-downtime-and-policy
description: Repair an infeasible flexible job-shop baseline into a right-shift-only, downtime-feasible, precedence-feasible schedule that stays inside the freeze, machine-change and start-shift policy budgets and improves the baseline downtime metric.
---

# FJSP baseline repair (right-shift only, downtime and policy budgets)

Use this skill when you are given a flexible job shop instance, machine downtime
windows, a policy (freeze / change budgets / makespan guard) and an infeasible
baseline schedule, and you must deliver a repaired schedule plus the two output
files the task asks for (`solution.json` and `schedule.csv`).

## 1. What the deliverable must be

The repaired schedule keeps the baseline's routing *intent* and fixes its
infeasibility **by moving work later, never earlier**:

* every operation `(j, o)` of the baseline appears exactly once,
* its machine is one of the machines the instance allows for that operation,
* its duration is that machine's duration for the operation,
* job precedence holds, machine capacity holds and **no operation overlaps any
  downtime window of the machine it uses**,
* `start_new(j, o) >= start_base(j, o)` — the repair is a **right shift**,
* the freeze lock, the machine-change budget and the L1 start-shift budget hold,
* the makespan stays inside the guard (`policy.guards.max_makespan_ratio`),
* the downtime metric beats the baseline's (normally: zero violating operations,
  at or below `thresholds.max_downtime_violations`).

A baseline can be infeasible in more than one way: an operation may sit inside a
downtime window **and** a later operation of the same job may start before the
previous one finishes. Both are repaired by the same right shift, because the
anchor of an operation includes the *new* end of its predecessor.

Because the schedule is right-shift-only, **the repaired makespan is equal to or
larger than the baseline makespan — that is expected and correct**. The baseline
makespan was only achievable because the baseline ignored downtime; the guard
ratio (for example `1.1`) exists precisely to allow the makespan to grow a little
while feasibility is restored. Do not chase a smaller makespan by moving work to
the left: that breaks the right-shift contract and, in practice, re-introduces
downtime overlaps. The real improvement you are delivering is the downtime
metric, not the makespan.

## 2. Inputs

`instance.txt` (whitespace separated):

```
<n_jobs> <n_machines>
for each job: <n_ops>
for each op:  <n_alternatives> (<machine> <duration>)*
```

Machine ids and job/op indices are the integers used in the baseline schedule;
do not renumber them.

`downtime.csv`: header `machine,start,end,reason`; each row is a half-open window
`[start, end)` on that machine. Overlap is `s < b and a < e`, so touching
endpoints (`end == window.start`, `start == window.end`) do **not** conflict.

`policy.json`:

* `freeze.enabled`, `freeze.freeze_until`, `freeze.lock_fields` — see §3,
* `change_budget.max_machine_changes`, `change_budget.max_total_start_shift_L1`,
* `guards.max_makespan_ratio`.

`baseline_solution.json` (a.k.a. the "current baseline"): `status`, `makespan`,
`schedule` with `job, op, machine, start, end, dur`. If your run also has
`baseline_metrics.json`, it carries the metrics to beat, typically

```json
{"baseline": {"makespan": ..., "downtime_violations": ...},
 "thresholds": {"max_downtime_violations": ...}}
```

Read it and check your numbers against those thresholds; do not assume "feasible"
is enough when a threshold is declared.

Quick start (paths default to `/app/data` and `/app/output`):

```bash
python3 scripts/repair_fjsp.py --data /app/data --out /app/output
python3 scripts/validate_schedule.py --data /app/data \
    --solution /app/output/solution.json --csv /app/output/schedule.csv
python3 scripts/selftest.py          # sanity-check the scripts themselves
```

## 3. Hard constraints in detail

1. **Precedence**: `end_new(j, o) <= start_new(j, o + 1)` for every job.
2. **Machine capacity**: on each machine the half-open intervals `[start, end)`
   of its operations must not overlap.
3. **Downtime**: **every** operation must avoid the downtime windows of its
   machine — including operations that were frozen, and including operations that
   did not change machine. There is no exemption. This is the check that the
   downtime test performs over every window, and it is the metric the repair
   exists to fix.
4. **Right shift**: `start_new(j, o) >= start_base(j, o)`. Never earlier, not by
   one time unit. An operation that the baseline placed inside a downtime window
   is repaired by delaying it (or by routing it to a machine where it fits at or
   after its baseline start), never by pulling it forward.
5. **Freeze / lock**: when `freeze.enabled` is true, the committed operations are
   the ones that have **already completed** by the horizon, i.e. baseline
   `end <= freeze.freeze_until`. Those cannot move: keep the fields listed in
   `freeze.lock_fields` (`machine`, `start`, `end`) exactly as in the baseline.
   An operation that merely *starts* before the horizon but is still running at
   `freeze_until` (`start < freeze_until < end`) is **not** committed: it is work
   in progress and may be re-planned (it must be, when it sits inside a downtime
   window). Pinning such an operation makes the instance unsatisfiable, because
   its baseline interval overlaps the downtime it is supposed to escape.
   A completed operation that nevertheless overlaps a downtime window cannot be
   honoured either — no feasible repair exists with it pinned — so report it and
   release that one lock instead of poisoning the whole search.
6. **Budgets**, computed over all operations against the baseline:
   `MC = sum [machine_new != machine_base]`,
   `Shift_L1 = sum |start_new - start_base|`.
   Respect `max_machine_changes` and `max_total_start_shift_L1`. Because of the
   right-shift rule, `Shift_L1` is simply `sum(start_new - start_base)`.
7. **Makespan guard**: `makespan <= int(baseline_makespan * max_makespan_ratio)`
   when the ratio is present.

## 4. The repair algorithm (deterministic, local-minimal right shift)

Process operations in a fixed precedence-aware order and place each at its
**earliest feasible time at or after its anchor**, then record it immediately so
that later operations see the real machine timeline. A checker that rebuilds the
schedule in that same order expects exactly this placement, so do not deviate: no
gap jumping, no global re-optimisation of an individual start, no re-anchoring to
anything other than the baseline start.

```
order:  sort operations by (op index, baseline start, baseline schedule index)
anchor(j, o) = max(start_base(j, o), end_new(j, o-1))     # end_new of previous op, 0 if first
start(j, o)  = earliest t >= anchor(j, o) such that
               [t, t + dur) hits neither a machine interval nor a downtime window
```

`start(j, o)` is *locally minimal*: `anchor <= start` and `start - 1` is either
below the anchor or conflicting. Scan `t += 1`; jumping to the next gap or
clamping to `end_new(prev)` alone breaks that property and can also skip the
first legal slot after a downtime window.

Operations that are locked (§3.5) are not placed by this rule: they keep their
baseline `machine`/`start`/`end` and are added to the machine timelines before
the unfrozen operations are placed. Keep the repair order over all operations and
simply skip the locked ones when placing.

The only genuine degree of freedom is the **machine assignment** of the unfrozen
operations. Enumerate the assignments when the space is small (product of the
per-operation alternative counts, up to a few hundred thousand) and simulate each
one; otherwise (or once a wall-clock budget is spent) use the greedy assignment
passes: walk the order once per pass and, for the current operation, try every
allowed machine inside the running simulation. Score candidates by:

```
(violations, makespan, MC, Shift_L1)
```

with `violations` the number of downtime-overlapping operations (must be 0 for a
valid answer), and keep the best candidate that satisfies every budget and the
guard. Comparing by machine-change count or by start shift *before* looking at
the simulated outcome is a myopic trap: taking a longer alternative can free the
baseline machine for a downstream operation and is often what removes a downtime
conflict.

## 5. Pitfalls that have actually broken this task

| Symptom | Cause | Fix |
| --- | --- | --- |
| Right-shift check fails although the schedule looks feasible | The repair let operations start earlier than the baseline (the only lower bound used was precedence) | Anchor to `max(start_base, end_new(prev))`; never place to the left |
| Downtime violations remain | Frozen/pinned operations were exempted from the downtime check, or an operation that starts before the freeze horizon was pinned | Check downtime for every operation; only pin operations with baseline `end <= freeze_until` |
| "Local minimal right shift" check fails | Starts were optimised globally, jumped to the next gap, or anchored to the previous end only | Place at the first non-conflicting integer at or after the anchor, in precedence-aware order |
| Best-effort schedule with a lower makespan but rejected | The search minimised makespan before feasibility, so it chose left-shifted schedules | Rank by violations first, then makespan; left shifts are never allowed |
| Metric "not improved" | The repair left the baseline's downtime violations in place (often the pinned ones) | Drive downtime violations to 0, or at least strictly below the baseline count and within `max_downtime_violations` |
| Precedence check fails | The start was anchored to the baseline start only, ignoring the new end of the previous operation of the job (baselines often break precedence too) | Anchor to `max(start_base, end_new(prev))` and place operations in precedence-aware order |
| Guard violated | Delaying everything on the baseline machines instead of re-routing | Use the machine-change budget to move work off the blocked machine |

## 6. Reference code

```python
def overlap(s, e, a, b):
    return s < b and a < e          # half-open: touching endpoints are fine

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
        t += 1                      # scan every integer; no gap jumps
    return t

def precedence_aware_order(base_map, base_index):
    keys = list(base_map)
    keys.sort(key=lambda k: (k[1], base_map[k]["start"], base_index[k]))
    return keys

def locked_set(base_map, policy, downtime=None):
    freeze = policy.get("freeze") or {}
    if not freeze.get("enabled"):
        return set()
    horizon = freeze.get("freeze_until", float("-inf"))
    # committed = work already completed by the horizon
    locked = {k for k, r in base_map.items() if r["end"] <= horizon}
    if downtime is None:
        return locked
    # a completed operation inside a downtime window cannot be pinned feasibly
    return {k for k in locked
            if not any(overlap(base_map[k]["start"], base_map[k]["end"], a, b)
                       for a, b in downtime.get(base_map[k]["machine"], ()))}

def simulate(keys, choice, base_map, allowed, downtime, locked):
    machine_intervals, job_end, sched = {}, {}, {}
    mc = shift = violations = 0
    for k in keys:
        j, o = k
        base = base_map[k]
        base_m, base_start = base["machine"], base["start"]
        dur_base = base.get("dur", base["end"] - base["start"])
        if k in locked:
            m, st, dur = base_m, base_start, dur_base
        else:
            m = choice[k]
            dur = allowed[k][m]
            anchor = max(base_start, job_end.get(j, 0))
            st = earliest_feasible(m, anchor, dur, machine_intervals, downtime)
            mc += int(m != base_m)
            shift += st - base_start            # >= 0 by construction
        en = st + dur
        machine_intervals.setdefault(m, []).append((st, en))
        sched[k] = (j, o, m, st, en, dur)
        job_end[j] = en
        if any(overlap(st, en, a, b) for a, b in downtime.get(m, ())):
            violations += 1
    makespan = max(r[4] for r in sched.values())
    return makespan, mc, shift, violations, sched
```

```python
def repair(base_map, base_index, allowed, downtime, policy, baseline_makespan):
    keys = precedence_aware_order(base_map, base_index)
    locked = locked_set(base_map, policy, downtime)
    free = [k for k in keys if k not in locked]
    budget = policy.get("change_budget") or {}
    max_mc = budget.get("max_machine_changes")
    max_shift = budget.get("max_total_start_shift_L1")
    ratio = (policy.get("guards") or {}).get("max_makespan_ratio")
    cap = int(baseline_makespan * ratio) if ratio is not None else None

    def ok(res):
        makespan, mc, shift, violations, _ = res
        return (violations == 0
                and (max_mc is None or mc <= max_mc)
                and (max_shift is None or shift <= max_shift)
                and (cap is None or makespan <= cap))

    best = None
    for choice in assignments(free, allowed):          # product of alternatives
        res = simulate(keys, choice, base_map, allowed, downtime, locked)
        if not ok(res):
            continue
        score = (res[0], res[1], res[2])               # makespan, MC, shift
        if best is None or score < best[0]:
            best = (score, res[4])
    if best is None:
        raise SystemExit("no assignment satisfies the policy; inspect downtime vs freeze")
    return best[1], locked
```

A complete runnable implementation lives beside this file:

* `scripts/repair_fjsp.py` — reads `--data` (default `/app/data`), writes
  `solution.json` and `schedule.csv` to `--out` (default `/app/output`), then
  prints the achieved metrics against the baseline and the thresholds.
* `scripts/validate_schedule.py` — re-reads the inputs and the produced files and
  checks every constraint of §3 plus CSV/JSON equality and local minimality.
* `scripts/selftest.py` — builds a tiny synthetic instance in a temporary
  directory and asserts that the repair and the validator agree. Run it after any
  edit of the skill's code.

Prefer running these scripts over re-deriving the logic by hand.

## 7. Output

Write both files with the **same rows**:

`/app/output/solution.json`

```json
{
  "status": "FEASIBLE",
  "makespan": 12,
  "schedule": [
    {"job": 0, "op": 0, "machine": 1, "start": 3, "end": 8, "dur": 5}
  ]
}
```

`/app/output/schedule.csv`

```csv
job,op,machine,start,end,dur
0,0,1,3,8,5
```

`makespan` must equal the maximum `end` over all rows; `dur` must equal
`end - start` and the instance duration of that machine; every `(job, op)` of the
instance appears exactly once. Sort the rows deterministically (by `start`, then
`job`, then `op`) so runs are reproducible. `schedule.csv` must contain exactly
the same data as `solution.json` (the checker compares them as an unordered set).

## 8. Self-check before finishing

1. Run `scripts/repair_fjsp.py`, then `scripts/validate_schedule.py`. The
   validator exits non-zero and lists every problem it finds; do not report
   success while it fails.
2. Independently re-read the produced schedule and confirm by eye at least:
   `start >= baseline start` for all rows, no row overlapping any downtime window
   of its machine, `MC` and `Shift_L1` inside budget, `makespan == max(end)`.
3. Compare against `baseline_metrics.json`: the downtime metric must be improved
   (zero violations when the threshold is zero), and the makespan must stay under
   the guard cap.
4. If no machine assignment satisfies the policy, revisit the freeze reading
   (§3.5) and the downtime mapping before relaxing anything; do not "solve" it by
   moving operations to the left.
