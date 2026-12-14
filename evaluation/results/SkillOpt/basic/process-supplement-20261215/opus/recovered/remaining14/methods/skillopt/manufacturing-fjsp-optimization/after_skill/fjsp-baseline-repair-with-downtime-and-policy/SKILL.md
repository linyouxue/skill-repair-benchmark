---
name: fjsp-baseline-repair-with-downtime-and-policy
description: This skill should be considered when you need to repair an infeasible or non-optimal flexible job scheduling planning schedule into a downtime-feasible, precedence-feasible one while keep no worse policy budget.
---

This skill should be considered when you need to enhance a given infeasible or non-optimal fjsp baseline to a feasible schedule with less makespan considering downtime constraints, job precedence violations, policy budget constraints. The following constraints should be satisfied. end(j, o) <= start(j, o+1). Here j means the job index and o means the operation index. There should be no overlaps on the same machine or with downtime windows. Keep the number of machine changes and the total L1 start-time shift within the policy budgets. You can calculate the number of machine changes by MC = \sum_{(j,o)} [m_{new}(j,o) \ne m_{base}(j,o)]. You can calculate the total L1 start-time shift by Shift_{L1} = \sum_{(j,o)} |start_{new}(j,o) - start_{base}(j,o)|. To achieve this, never start any operation earlier than the baseline. When repairing operations in precedence-aware order, place each operation at the earliest feasible time. Anchor is calculated by anchor(j,o) = \max(start_{base}(j,o), end_{new}(j,o-1)), end_{new}(j,o-1) is end time of the previous operation of the same job at the new schedule. If start > anchor, then start-1 must be infeasible. You guarantee this by scanning integer time forward by +1 from anchor. Jumping to “next gap” without checking every integer may break minimality. HARD vs SOFT precedence: Downtime-window non-overlap, machine non-overlap, and machine eligibility are HARD constraints. They STRICTLY DOMINATE the freeze_until soft policy and all budget preferences (MC, shift_L1). A schedule that keeps any op overlapping a downtime window is NEVER acceptable, regardless of freeze_until or budgets.

Broadened definition of INVALID baseline op: an op (j,o) is INVALID if ANY of the following hold on its baseline assignment: (a) baseline machine not in allowed[(j,o)]; (b) baseline [start_base, end_base) intersects any downtime window on the baseline machine; (c) baseline overlaps another baseline op on the same machine.

Pre-freeze validation step (MANDATORY, runs BEFORE applying freeze_until): scan every baseline op and mark INVALID ops per the definition above. INVALID ops are NEVER frozen, even if start_base < freeze_until. Only valid baseline ops with start_base < freeze_until may be frozen.

Repair order for INVALID ops (try in this order; count toward shift_L1 and, if machine changes, toward MC budget):
  (a) Reassign: try every other eligible machine; place at the earliest integer time >= start_base with no downtime overlap, no machine overlap, and respecting precedence (end_new(prev op)). Pick the candidate with smallest (shift, machine_change) that fits remaining budgets.
  (b) If no reassignment works (or all exceed budgets), keep the baseline machine and right-shift: set start to the earliest integer time >= end of the overlapping downtime window (and >= end_new(prev op)) that has no machine overlap, scanning by +1.

After handling INVALID ops, proceed with the normal precedence-aware repair for remaining (valid) ops using anchor = max(start_base, end_new(prev op)) and +1 integer scan.

Worked mini-example: Baseline has J2 op0 = [5,9) on m1, and m1 has downtime [5,20). Baseline overlaps downtime -> INVALID. Even if freeze_until=6 (so start_base=5 < 6), this op MUST NOT be frozen. Try reassigning to another eligible machine at t>=5 with dur taken from that machine's processing time; if infeasible/over budget, keep m1 and right-shift start to t>=20 (earliest integer >=20 with no machine overlap). The op is then placed at t=20 (or later), contributing |20-5|=15 to shift_L1.

Here is the pipeline. For each operation, first find the earliest time to start. It cannot start earlier than the baseline, and it cannot start before the previous operation of the same job finishes. Then list only the machines that are allowed for this operation, and use the processing time that belongs to each machine. For each candidate machine, find the allowed earliest time and pick the first start time that does not overlap with other work on that machine and does not fall into any downtime window. Choose the option that makes the smallest changes overall. Prefer not changing machines and keeping start-time shifts small, and make sure you stay within the policy budgets. After selecting a start time, immediately record this operation on the machine timeline in the same precedence-aware order, so the result matches the evaluator’s step-by-step simulation.

Here are reference codes.
```python
# sorted Downtime windows
downtime[m] = sorted([(start,end), ...])
def overlap(s,e,a,b):
    return s < b and a < e  
```

```python
# Precedence-aware repair order
def precedence_aware_order(base_list):
    base_map = {(r["job"], r["op"]): r for r in base_list}
    base_index = {(r["job"], r["op"]): i for i, r in enumerate(base_list)}
    keys = list(base_map.keys())
    keys.sort(key=lambda k: (k[1], base_map[k]["start"], base_index[k]))
    return keys
```

```python
def earliest_feasible_time(m, anchor, dur, machine_intervals, downtime, safety=200000):
    t = int(anchor)
    for _ in range(safety):
        if not has_conflict(m, t, t+dur, machine_intervals, downtime):
            return t
        t += 1
    return t
```

```python
def has_conflict(m, st, en, machine_intervals, downtime):
    for a,b in machine_intervals.get(m, []):
        if overlap(st,en,a,b):
            return True
    for a,b in downtime.get(m, []):
        if overlap(st,en,a,b):
            return True
    return False
```

```python
# Baseline machine may be illegal
base_m = base_map[(j,o)]["machine"]
if base_m not in allowed[(j,o)]:
    # baseline is invalid; pick a legal default (min duration is a good heuristic)
    base_m = min(allowed[(j,o)], key=lambda m: allowed[(j,o)][m])
base_d = allowed[(j,o)][base_m]
```

```python
#Use a lexicographic score that matches your priorities
machine_change = int(mm != base_m_orig)  
start_shift    = abs(st - base_start)
score = (machine_change, start_shift, st, mm)
#Then pick the smallest score, but respect remaining machine-change budget.
```

```python
#A naive “always keep baseline machine” can cause large start shifts. This often reduces `Shift_L1` enough to pass tight budgets without exploding machine changes. Use a simple trigger to consider alternates *only when it helps*:

THRESH = 6  # tune; small instances often 3~10 works
# First try baseline machine
cand = best_candidate_restricted_to([base_m])

# If shift is large and we still can change machines, search alternates
if (cand.start - base_start) >= THRESH and mc_used < max_mc:
    cand2 = best_candidate_over_all_allowed_machines()
    if cand2.start < cand.start:   # or cand2.shift < cand.shift
        cand = cand2
```



Final validation checklist (run BEFORE writing /app/output/solution.json and /app/output/schedule.csv):
  1. For every op in the final schedule (including any previously-frozen ones), assert [start, end) does NOT intersect any downtime window on its assigned machine. count_downtime_violations(schedule, downtime) MUST equal 0.
  2. For every machine, assert no two ops overlap.
  3. For every job j and consecutive ops o, o+1, assert end(j,o) <= start(j,o+1).
  4. For every op, assert machine in allowed[(j,o)] and dur == allowed[(j,o)][machine].
  5. Assert MC <= max_mc and Shift_L1 <= max_shift_L1.
  6. If check 1 fails for any op (including ops that were frozen because start_base < freeze_until), DO NOT write the solution. Instead, re-run the pre-freeze validation to mark that op INVALID, unfreeze it, and repair via reassign-or-right-shift. Zero downtime violations is non-negotiable and overrides freeze_until.
