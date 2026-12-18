---
name: fjsp-baseline-repair-with-downtime-and-policy
description: This skill should be considered when you need to repair an infeasible or non-optimal flexible job scheduling planning schedule into a downtime-feasible, precedence-feasible one while keep no worse policy budget.
---

This skill should be considered when you need to turn a given infeasible or non-optimal flexible job shop (FJSP) baseline into a feasible schedule with **less or equal makespan** (never worse than the baseline), considering downtime constraints, job precedence, freeze/lock policy and change budgets.

## Constraints

An operation is `(j, o)` where `j` is the job index and `o` is the operation index within the job.

1. **Precedence**: `end(j, o) <= start(j, o+1)` for every job `j`.
2. **Machine capacity**: no two operations on the same machine overlap in time.
3. **Downtime**: no operation may overlap a downtime window of the machine it uses. Use half-open overlap: `overlap(s, e, a, b) == (s < b and a < e)`. Endpoints that merely touch (`end == downtime.start`) are fine.
4. **Freeze / lock policy** (`policy.freeze`): if `freeze.enabled` is true, every baseline operation whose **baseline start** is `< freeze.freeze_until` is **pinned** — its `machine`, `start` and `end` must stay exactly as in the baseline for the fields listed in `freeze.lock_fields`. A pinned operation is treated as already committed: it occupies its machine interval, but it is **exempt from the downtime check** (it was committed in the past and can no longer be moved). Do not try to "repair" a frozen operation; leave it where the baseline put it and carry on with the unfrozen ones.
5. **Change budgets** (`policy.change_budget`), counted over **all** operations, frozen ones included (they contribute 0):
   - Machine changes: `MC = sum over (j,o) of [m_new(j,o) != m_base(j,o)]`
   - L1 start shift: `Shift_L1 = sum over (j,o) of |start_new(j,o) - start_base(j,o)|`
   - Respect `max_machine_changes` and `max_total_start_shift_L1`.
6. **Makespan guard** (`policy.guards.max_makespan_ratio`): `makespan_new <= int(baseline_makespan * max_makespan_ratio)` when that field is present.
7. **Objective**: the delivered schedule must be **feasible** (all of the above) and must have **makespan no worse than the baseline**; aim to beat the baseline's makespan if feasible. In many instances the baseline's reported makespan is optimistic (the baseline itself violates downtime), and the true optimum equals the baseline makespan once downtime is respected. In that case matching the baseline makespan with a fully feasible schedule is the correct answer — do **not** accept a worse makespan just because your heuristic failed to find the better one.

## The critical correction: operations MAY start earlier than the baseline

Earlier versions of this skill stated "never start any operation earlier than the baseline." **That rule is wrong and it is the main cause of suboptimal or failing repairs.** A start time `start_new(j,o) < start_base(j,o)` is perfectly legal whenever precedence and capacity and downtime permit it; it simply increases `Shift_L1` (because of the `abs`). Moving an operation *earlier* often frees a machine or a job chain and lets later operations finish sooner, lowering makespan. The only hard lower bound on a start time is:

```
lower(j,o) = 0                     if o is the first operation of job j
lower(j,o) = end_new(j, o-1)       otherwise   (precedence)
```

Do **not** clamp to `start_base(j,o)`. Drop any `max(start_base, ...)` anchor and instead scan upward from the precedence lower bound. You will pay a larger `Shift_L1`, but that is the *purpose* of the shift budget. Only the budgets and the freeze pin the schedule; the baseline start is a scoring reference, not a constraint.

## Procedure (works, matches a step-by-step evaluator)

Work through **unfrozen** operations in a fixed precedence-aware order and, for each, place it at the earliest feasible time on the chosen machine. Then record it immediately, so a later operation sees the real machine timeline.

1. Parse `instance.txt`, `downtime.csv`, `policy.json` and the baseline schedule.
2. Determine the frozen set (baseline `start < freeze.freeze_until` when freeze is enabled). Pin them at their baseline `machine/start/end`; add their intervals to the machine timelines.
3. Build the repair order over the unfrozen operations, sorted by `(o, start_base, baseline_index)` (see code below).
4. Choose a machine assignment for the unfrozen operations. Because the greedy `(machine_change, shift)` lexicographic choice is myopic — it cannot see that taking a *longer* alternate machine can free the baseline machine for a downstream job — enumerate machine assignments when the instance is small enough (`product of per-op alternative counts <= ~200_000`), and otherwise use the greedy with an explicit alternate pass (below). For each candidate assignment, simulate the placement, then score by:
   - hard feasibility + budgets first (discard infeasible / over-budget candidates),
   - then `(makespan, MC, Shift_L1)` lexicographically.
   You want the assignment with the **smallest makespan** that respects all budgets.
5. Placement of one operation on a chosen machine (this is the heart of a correct simulation):
   ```
   t = lower(j,o)                     # 0 or end_new of previous op of the job
   while conflict(m, t, t+dur):       # overlap with existing machine intervals or downtime
       t += 1                         # scan every integer, do not jump to "next gap"
   start = t; end = t + dur
   ```
   Scanning `+1` (not jumping to the next gap) is what guarantees the best possible (earliest) start for that machine/assignment.
6. Emit the final schedule and, before finishing, **validate it yourself** (script below):
   - precedence holds for every consecutive op pair,
   - no machine overlap among non-frozen ops, frozen intervals included in the timelines,
   - no downtime overlap except frozen ops,
   - `MC` and `Shift_L1` within budget,
   - `makespan == max(end)`,
   - `solution.json` and `schedule.csv` contain the **identical** rows.

## Greedy fallback (when enumeration is too large)

If the search space is too big to enumerate, do the greedy pass but make it look one step ahead so it does not lock onto the baseline machine:

```
cand_base = best_placement_for([base_m])
score_base = (cand_base.end, shift(cand_base))       # prefer EARLIER END, not just smaller shift
best = cand_base
for m in allowed[(j,o)]:
    if m == base_m and base_m in allowed[(j,o)]:
        continue
    if mc_used + 1 > max_mc:
        continue
    cand = best_placement_for([m])
    if (cand.end, shift(cand)) < (best.end, shift(best)):
        best = cand
```

Then optionally re-run with the alternate chosen for one critical operation (the one whose job chain ends latest) and keep whichever full schedule has the smaller makespan. **Prefer comparing `end` (makespan) over `start`/`shift`** — an alternate that ends the same but frees the machine is often better for the absorbing job.

## Reference code

```python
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

def earliest_feasible(m, lower, dur, machine_intervals, downtime, safety=10_000_000):
    t = int(lower)
    for _ in range(safety):
        if not has_conflict(m, t, t + dur, machine_intervals, downtime):
            return t
        t += 1                       # scan every integer; no gap jumps
    raise RuntimeError("no feasible time found")
```

```python
# Precedence-aware repair order
def precedence_aware_order(base_list):
    base_make = {(r["job"], r["op"]): r for r in base_list}
    base_index = {(r["job"], r["op"]): i for i, r in enumerate(base_list)}
    keys = list(base_make)
    keys.sort(key=lambda k: (k[1], base_make[k]["start"], base_index[k]))
    return keys
```

```python
# Minimum possible start (precedence only; the baseline start is NOT a lower bound)
def lower_bound(j, o, job_end):
    return job_end.get(j, 0)
```

```python
# Full simulation for one machine assignment. keys are already in repair order.
def simulate(keys, choice, base_map, allowed, downtime, machine_intervals, job_end, frozen):
    sched = {}
    mc = 0
    shift = 0
    for (j, o) in keys:
        br = base_map[(j, o)]
        base_m = br["machine"]
        base_start = br["start"]
        if (j, o) in frozen:
            m = base_m
            st = base_start
            dur = br["dur"] if "dur" in br else br["end"] - br["start"]
            machine_intervals.setdefault(m, []).append((st, st + dur))
            sched[(j, o)] = (j, o, m, st, st + dur, dur)
            job_end[j] = st + dur
            continue
        m = choice[(j, o)]
        d = allowed[(j, o)][m]
        st = earliest_feasible(m, lower_bound(j, o, job_end), d, machine_intervals, downtime)
        machine_intervals.setdefault(m, []).append((st, st + d))
        sched[(j, o)] = (j, o, m, st, st + d, d)
        job_end[j] = st + d
        if m != base_m:
            mc += 1
        shift += abs(st - base_start)
    makespan = max(r[4] for r in sched.values())
    return makespan, mc, shift, sched
```

```python
# Enumerate machine assignments when small enough; otherwise use the greedy in the section above.
def repair(base_list, allowed, downtime, policy):
    ...   # build base_map, frozen, keys, then:
    unfrozen = [k for k in keys if k not in frozen]
    best = None
    for combo in itertools.product(*[sorted(allowed[k]) for k in unfrozen]):
        choice = dict(zip(unfrozen, combo))
        makespan, mc, shift, sched = simulate(keys, choice, base_map, allowed, downtime, frozen)
        if mc > max_mc or shift > max_shift or makespan > max_makespan:
            continue
        key = (makespan, mc, shift)
        if best is None or key < best[0]:
            best = (key, sched, choice)
    assert best is not None, "no assignment satisfies the policy budgets"
    return best
```

A complete, runnable implementation lives beside this file: `scripts/repair_fjsp.py` (reads `/app/data`, writes `/app/output/solution.json` + `schedule.csv`) and `scripts/validate_schedule.py` (re-checks feasibility and budgets). Prefer running them over re-deriving the logic.

## Output

Write both files with **identical rows**:

- `/app/output/solution.json`
  ```json
  {
    "status": "FEASIBLE",
    "makespan": <int>,
    "schedule": [
      {"job": <int>, "op": <int>, "machine": <int>, "start": <int>, "end": <int>, "dur": <int>}
    ]
  }
  ```
- `/app/output/schedule.csv` with header `job,op,machine,start,end,dur` and one row per operation, in the **same order** as `solution.json`.

Sort the schedule rows deterministically (e.g. by `(start, job, op)`). `makespan` must equal the maximum `end` over all rows. `dur` must equal `end - start`.

## Self-check before finishing

Run the validation pass that comes with the skill (`scripts/validate_schedule.py`). It re-parses the instance/baseline/policy, checks precedence, machine overlap, downtime (with frozen exemption), budgets, makespan consistency and CSV/JSON equality. Do not report success if any check fails — report the offending operation instead and fix it.

If the correct answer turns out to be makespan equal to the baseline (the common case when the baseline is only infeasible, not genuinely suboptimal), state it plainly: a feasible schedule at the baseline makespan is a successful repair; do not declare a worse number "optimal" just because your search stopped there. Ascertain whether a lower makespan exists (enumerate, or check whether an earlier start on any bottleneck chain would help) before declaring any number optimal.
