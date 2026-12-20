---
name: fjsp-baseline-repair-with-downtime-and-policy
description: Repair an infeasible or non-optimal FJSP baseline into a downtime-feasible,
  precedence-feasible schedule that respects the policy budgets (freeze, machine changes,
  L1 start shift, makespan ratio).
---

## Steps
1. Parse the instance, downtime and policy files before planning anything. From `instance.txt` read the job/op structure and the allowed `(machine, duration)` alternatives per operation. From `downtime.csv` read each machine's forbidden windows, sorted: `downtime[m] = sorted([(start,end), ...])`. From `policy.json` read `freeze_until`, the frozen `lock_fields`, `max_machine_changes`, `max_total_start_shift_L1`, and `max_makespan_ratio`. Also read the baseline solution and its metrics; treat every `max_*`/violation knob with value 0 as a hard threshold (e.g. `max_downtime_violations: 0`). Compute the makespan cap as `ceil(max_makespan_ratio * baseline_makespan)`.
2. Apply the freeze rule literally. Any operation whose baseline start is `< freeze_until` is pinned to its baseline machine, start and end — do not move it, even if that pinned interval overlaps a downtime window. The freeze is a policy commitment, so such an overlap counts as inherited, not as a violation you must repair. Only operations with baseline start `>= freeze_until` are free to be re-placed.
3. Compute a lower bound on the achievable makespan before you commit to a method. For the frozen prefix, the makespan floor is at least `max(baseline start of frozen ops + their remaining job chain)` on each job, and also at least `frozen_end + sum of remaining durations on that job's own machine path`. Compare this floor with the makespan cap and with the baseline makespan. If the floor already exceeds the baseline makespan, a strictly smaller makespan is **not attainable** under the freeze — say so explicitly instead of claiming a heuristic result proves it. (Concretely: a frozen operation overlapping a downtime window forces the rest of its job chain to start after that window on that machine, which pushes the job's tail out.)
4. Search the space of schedules with a method that is wide enough to justify any optimality claim. Do not rely on forward-only greedy placement alone: a greedy that anchors at `max(base_start, prev_end)` and only pushes operations later never re-sequences operations on a machine, so its result is an upper bound, not an optimum. Either (a) enumerate all allowed machine assignments for the free operations **and** all machine orderings / list-scheduling priorities (e.g. permutations of the free ops per machine, or a priority-rule sweep such as SPT/LPT/most-work-remaining), evaluating each candidate with the placement routine in step 5; or (b) run a small branch-and-bound / local search (shift, swap, insert) over both machine assignment and sequencing. Report the best makespan found and state which search space was covered.
5. Place operations in precedence-aware order, and record results immediately so the schedule matches the evaluator's step-by-step simulation. Order keys by `(op index, baseline start, baseline index)`.
   ```python
   def precedence_aware_order(base_list):
       base_map = {(r["job"], r["op"]): r for r in base_list}
       base_index = {(r["job"], r["op"]): i for i, r in enumerate(base_list)}
       keys = list(base_map.keys())
       keys.sort(key=lambda k: (k[1], base_map[k]["start"], base_index[k]))
       return keys
   ```
   For each operation the anchor is `anchor = max(base_start, end of the previous operation of the same job in the new schedule)`; never start earlier than the baseline. Scan integer time forward by +1 from the anchor so minimality holds — jumping to the next gap can skip feasible earlier starts.
   ![context image](precedence_order.png)
6. Check feasibility of a candidate start with the standard overlap test against both other operations on the machine and that machine's downtime windows:
   ```python
   def overlap(s,e,a,b):
       return s < b and a < e
   def has_conflict(m, st, en, machine_intervals, downtime):
       for a,b in machine_intervals.get(m, []):
           if overlap(st,en,a,b): return True
       for a,b in downtime.get(m, []):
           if overlap(st,en,a,b): return True
       return False
   def earliest_feasible_time(m, anchor, dur, machine_intervals, downtime, safety=200000):
       t = int(anchor)
       for _ in range(safety):
           if not has_conflict(m, t, t+dur, machine_intervals, downtime):
               return t
           t += 1
       return t
   ```
7. Choose among machines with a lexicographic score that reflects the budgets: `(machine_change, start_shift, start, machine)` where `machine_change = int(m != base_m_orig)` and `start_shift = abs(start - base_start)`. Respect the remaining machine-change budget while scoring. If the baseline machine is not in the allowed set for that operation, the baseline is invalid — fall back to the lowest-duration allowed machine as the reference.
   ```python
   base_m = base_map[(j,o)]["machine"]
   if base_m not in allowed[(j,o)]:
       base_m = min(allowed[(j,o)], key=lambda m: allowed[(j,o)][m])
   ```
8. Try the baseline machine first; only consider alternates when it clearly helps. A naive "always keep baseline machine" can blow up the start shift, while always switching blows the machine-change budget:
   ```python
   THRESH = 6  # small instances: 3~10
   cand = best_candidate_restricted_to([base_m])
   if (cand.start - base_start) >= THRESH and mc_used < max_mc:
       cand2 = best_candidate_over_all_allowed_machines()
       if cand2.start < cand.start:
           cand = cand2
   ```
9. Self-validate the finished schedule before writing anything: re-check precedence for every job, machine capacity (no two operations overlap on the same machine), no overlap with any downtime window for non-frozen operations, `machine_changes <= max_machine_changes`, `shift_L1 <= max_total_start_shift_L1`, and `makespan <= ceil(ratio * baseline_makespan)`. Compute `end = start + dur` from the chosen machine's duration.
10. Write `/app/output/solution.json` with `status` (`FEASIBLE`), `makespan`, and the `schedule` list of `{job, op, machine, start, end, dur}`, and write `/app/output/schedule.csv` with exactly the same rows and the columns `job,op,machine,start,end,dur`. Verify the two files agree row-for-row after writing.
11. Report honestly in the final message. State the achieved makespan, the violation count, the budget usage (e.g. `mc 0/4`, `shift 47/120`), whether all hard constraints hold — and separately, whether the makespan is actually lower than the baseline. If the freeze makes a lower makespan unattainable, show the lower-bound argument (step 3) that establishes this, rather than asserting optimality from a single heuristic or a machine-assignment-only enumeration.
## Expected Result
`/app/output/solution.json` and `/app/output/schedule.csv` describe the same feasible schedule: precedence holds within every job, no machine is double-booked, no non-frozen operation overlaps a downtime window, machine changes and L1 start shift are within budget, and the makespan respects the policy ratio cap. The final answer reports the achieved makespan and budget usage precisely, and only claims minimality where a lower bound or a genuinely exhaustive search over both machine assignment and sequencing backs it.
