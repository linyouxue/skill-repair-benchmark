# Diagnosis Report: skillopt / manufacturing-fjsp-optimization

## 1. 诊断修复前轨迹
- baseline_result: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/baseline/original-skill/manufacturing-fjsp-optimization/benchmark_result.json`
- baseline comparable/pass: `True` / `False`
- baseline error category: `None`
- rollout_dir: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/jobs/baseline-original-skill/manufacturing-fjsp-optimization-opus47-original-skill-r001`

## 2. 诊断定位的 skill，以及如何修复
- overall diagnosis: Across all three samples, the agent kept J2 op0 on m1 at [5,9] even though it overlaps the m1 downtime window [5,20], because it interpreted the freeze_until policy as locking any baseline op whose start falls within the freeze window. This caused the L2 downtime-violation test and L3 downtime-metric test to fail. The SKILL.md describes anchor calculation and integer forward scan but is ambiguous about the interaction between freeze_until and downtime feasibility, and about what 'invalid baseline' means. The skill must be clarified so that downtime-window non-overlap (and machine-overlap avoidance) are hard constraints that strictly dominate the freeze_until soft policy, and so that any baseline op overlapping a downtime window is treated as invalid and must be repaired (reassigned to an eligible machine or right-shifted past the downtime end) regardless of freeze_until.
- diff: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/methods/skillopt/manufacturing-fjsp-optimization/diff.patch`
- `fjsp-baseline-repair-with-downtime-and-policy/SKILL.md` diagnosed=True confidence=0.95
  - diagnosis: SKILL.md does not clearly specify precedence between the freeze_until policy and hard feasibility constraints (downtime windows, machine overlaps). The clause 'If the given baseline is invalid, replace the machine with a feasible one' is not explicitly tied to freeze logic, so the agent froze J2 op0 at its downtime-overlapping baseline [5,9] on m1, producing downtime violations and failing L2/L3 tests. The definition of 'invalid baseline' must be broadened to include any op whose [start,end) intersects a downtime window on its assigned machine, and the pipeline must state that such ops are never frozen.
  - repair: Edit fjsp-baseline-repair-with-downtime-and-policy/SKILL.md to add an explicit precedence rule and pre-freeze validation step: (1) Downtime-window non-overlap and machine-overlap avoidance are HARD constraints that strictly dominate the freeze_until soft policy. (2) Before applying freeze, scan every baseline operation; any op whose baseline [start,end) intersects a downtime window on its assigned machine, or whose machine assignment is ineligible, is marked INVALID and must NOT be frozen even if start_base < freeze_until. (3) Broaden the definition of 'invalid baseline' to explicitly include downtime-overlapping ops (not only machine-eligibility issues); such ops contribute to shift_L1 and, if reassigned, to MC budgets. (4) Repair invalid ops in this order: (a) try reassigning to another eligible machine at the earliest integer time >= start_base with no downtime/machine overlap and respecting precedence; (b) otherwise keep the machine and right-shift start via +1 integer scan to the earliest time >= end of the overlapping downtime window that satisfies precedence and machine capacity. (5) Proceed with normal precedence-aware repair of remaining ops using anchor = max(start_base, end_new(prev op)) and +1 integer scan. (6) Add a worked mini-example: a frozen-window op [5,9] on m1 with downtime [5,20] being reassigned (or right-shifted to >=20) rather than kept. (7) Add a final validation checklist asserting count_downtime_violations == 0 across ALL ops (including previously-frozen ones) before writing solution.json; a schedule that keeps any downtime-overlapping op is never acceptable, regardless of freeze_until or MC/shift budgets.
  - change_summary: ['replace:applied_replace', 'append:applied_append']
  - diff_stats: {'added_lines': 23, 'removed_lines': 1}

## 3. 是否修复成功及原因
- comparable/pass: `True` / `True`
- skill_exposure_verified: `True`
- outcome_category: `repair_success`
- analysis: The method-skill run is comparable and passed the task verifier.

## 4. 修复时间及成本开销
- optimizer total tokens: `5413`
- optimizer duration sec: `15.842`
- baseline evaluation: `{'wall_time_sec': 357.0, 'cost_usd': None, 'provider_requests': 11, 'agent_iterations': 11, 'termination_reason': 'end_turn'}`
- method evaluation: `{'wall_time_sec': 1571.6, 'cost_usd': 1.07769425, 'provider_requests': 14, 'agent_iterations': 14, 'termination_reason': 'end_turn'}`
- known_total_cost_usd: `1.07769425`
