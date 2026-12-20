# Diagnosis Report: skillopt / energy-ac-optimal-power-flow

## 1. 诊断修复前轨迹
- baseline_result: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/baseline/original-skill/energy-ac-optimal-power-flow/benchmark_result.json`
- baseline comparable/pass: `True` / `False`
- baseline error category: `None`
- rollout_dir: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/jobs/baseline-original-skill/energy-ac-optimal-power-flow-opus47-original-skill-r001`

## 2. 诊断定位的 skill，以及如何修复
- overall diagnosis: The ACOPF solver produces an optimal, feasible solution with all power balance, voltage, and branch limit tests passing. The sole failure is an internal consistency check: total_losses_MW (423.88) differs from total_generation_MW - total_load_MW (425.12) by 1.24 MW, exceeding the 1.0 MW tolerance. The agent computed total_losses_MW independently by summing branch flows (P_ij + P_ji) across all branches, which (a) omits bus shunt real-power dissipation (Gs*|V|^2), and (b) accumulates small floating-point/solver-tolerance residuals versus the generation-minus-load identity. The fix is a reporting convention: when total_generation_MW, total_load_MW, and total_losses_MW appear together in a summary, total_losses_MW must be computed as the identity total_generation_MW - total_load_MW, guaranteeing self-consistency. Both ac-branch-pi-model (where branch-loss summation is natural) and power-flow-data (where aggregate reporting conventions belong) need explicit guidance; the NLP solver formulation itself is not implicated.
- diff: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/methods/skillopt/energy-ac-optimal-power-flow/diff.patch`
- `ac-branch-pi-model/SKILL.md` diagnosed=True confidence=0.8
  - diagnosis: The skill shows how to compute per-branch flows and losses via P_ij + P_ji but does not warn that summing these across all branches to report total_losses_MW will (a) omit bus shunt real-power dissipation sum(Gs_i * |V_i|^2) * baseMVA, and (b) accumulate ~1 MW of floating-point/solver-tolerance error versus the energy-balance identity gen - load. This directly caused the 1.24 MW inconsistency failure.
  - repair: Add a 'Reporting aggregate losses' section stating: when a summary report requires total_generation_MW, total_load_MW, and total_losses_MW to be internally consistent (identity gen = load + losses within ~1 MW tolerance), compute total_losses_MW := total_generation_MW - total_load_MW directly rather than summing branch (P_ij + P_ji). If branch-loss summation is used, it MUST include bus shunt real-power dissipation sum(Gs_i * |V_i|^2) * baseMVA, since shunt conductance consumes real power not captured by the branch pi-model. Include a short code snippet showing both equivalent forms and warn that mixing conventions (branch losses without shunt term vs. Pd-only load) is the typical cause of internal-consistency verifier failures.
  - change_summary: ['insert_after:applied_insert_after']
  - diff_stats: {'added_lines': 26, 'removed_lines': 0}
- `casadi-ipopt-nlp/SKILL.md` diagnosed=False confidence=n/a
  - diagnosis: 
  - repair: 
  - change_summary: []
  - diff_stats: {'added_lines': 0, 'removed_lines': 0}
- `power-flow-data/SKILL.md` diagnosed=True confidence=0.7
  - diagnosis: The skill covers parsing MATPOWER data and per-unit conventions but gives no guidance on producing internally consistent aggregate summary quantities. It does not clarify whether 'load' in a report should include bus shunt consumption (Gs*|V|^2) or only Pd, nor that total_losses_MW should be reported as the identity gen - load to avoid drift from independent branch-loss accounting.
  - repair: Add a 'Reporting aggregate quantities consistently' subsection specifying: total_load_MW := sum(bus[PD]) across all buses (explicit demand only, excluding shunt Gs); total_generation_MW := sum(gen.pg_MW) across generators (from decision variables); total_losses_MW := total_generation_MW - total_load_MW by construction. Emphasize these three quantities must satisfy the identity exactly (to within solver feasibility tolerance ~1 MW) and that computing losses independently from branch flows introduces inconsistency due to shunt conductance and floating-point accumulation. Give a 3-5 line code snippet and recommend tightening IPOPT tol/constr_viol_tol (e.g., 1e-9) only if separate branch-loss accounting is genuinely required elsewhere.
  - change_summary: ['replace:applied_replace']
  - diff_stats: {'added_lines': 26, 'removed_lines': 0}

## 3. 是否修复成功及原因
- comparable/pass: `True` / `True`
- skill_exposure_verified: `True`
- outcome_category: `repair_success`
- analysis: The method-skill run is comparable and passed the task verifier.

## 4. 修复时间及成本开销
- optimizer total tokens: `8912`
- optimizer duration sec: `14.591`
- baseline evaluation: `{'wall_time_sec': 467.5, 'cost_usd': None, 'provider_requests': 12, 'agent_iterations': 12, 'termination_reason': 'end_turn'}`
- method evaluation: `{'wall_time_sec': 3104.4, 'cost_usd': 2.01347525, 'provider_requests': 47, 'agent_iterations': 47, 'termination_reason': 'end_turn'}`
- known_total_cost_usd: `2.01347525`
