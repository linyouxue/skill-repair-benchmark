# Diagnosis Report: skillopt / adaptive-cruise-control

## 1. 诊断修复前轨迹
- baseline_result: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/baseline/original-skill/adaptive-cruise-control/benchmark_result.json`
- baseline comparable/pass: `True` / `False`
- baseline error category: `None`
- rollout_dir: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/jobs/baseline-original-skill/adaptive-cruise-control-opus47-protocol-v1-r001`

## 2. 诊断定位的 skill，以及如何修复
- overall diagnosis: The ACC simulation passes 11/12 tests but fails distance control steady-state error (measured 2.56m > 2.0m target) during the t=50-60s follow-mode window. Root cause: PID distance-loop gains (kp=0.2, ki=0.1, kd=0.1) are too conservative and the controller is structured as a single loop mapping distance error directly to acceleration rather than a cascaded distance→speed→acceleration design. Secondary issue: the agent self-measured steady-state error on a different window (40-70s) than the verifier (50-60s, follow mode only), masking the problem. The pid-controller and vehicle-dynamics skills need concrete guidance on cascaded ACC control architecture and tuning for distance-following loops; simulation-metrics needs guidance on task-specified evaluation windows.
- diff: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/methods/skillopt/adaptive-cruise-control/diff.patch`
- `csv-processing/SKILL.md` diagnosed=False confidence=n/a
  - diagnosis: 
  - repair: 
  - change_summary: []
  - diff_stats: {'added_lines': 0, 'removed_lines': 0}
- `pid-controller/SKILL.md` diagnosed=True confidence=0.85
  - diagnosis: The skill shows a generic PID implementation but provides no guidance on tuning gains for a distance-following loop or on cascaded control structures (outer distance loop feeding inner speed loop). Agents pick overly conservative gains (kp=0.2, ki=0.1) that leave persistent steady-state errors >2m during sustained follow phases. The skill also lacks guidance on resetting/seeding integrator state across mode transitions (cruise↔follow↔emergency) to prevent windup from corrupting follow-phase settling.
  - repair: Add a section on tuning PID for ACC distance control recommending a cascaded architecture: distance PID output becomes a speed adjustment (target_speed = lead_speed + distance_pid_output), which feeds the inner speed PID producing acceleration — NOT direct distance-to-acceleration mapping. Provide tuning starting points for the distance loop (kp 0.5-1.0, ki 0.1-0.3 to eliminate steady-state error within ~10s, kd 0.0-0.1) and explicitly warn that low kp with low ki produces persistent steady-state errors >2m. Include a worked example validating steady-state error <1m with margin. Document resetting or seeding PID integrator state on mode transitions, and ensure anti-windup clamping does not prevent integral accumulation needed to close steady-state error during sustained following.
  - change_summary: ['append:applied_append']
  - diff_stats: {'added_lines': 57, 'removed_lines': 0}
- `simulation-metrics/SKILL.md` diagnosed=True confidence=0.45
  - diagnosis: The skill's steady_state_error helper uses a generic trailing fraction of the trajectory, but task verifiers often evaluate a specific time window and mode filter (here t∈[50,60]s with mode=='follow'). The agent measured SSE over 40-70s and reported 0.099m, but the verifier measured 2.56m over the specified window — the mismatch prevented the agent from self-detecting the failure.
  - repair: Add a note that steady-state error should be evaluated over the exact time window and mode filter specified by the task (not a generic trailing fraction), and provide a helper signature like `window_mean_abs_error(times, values, target, t_start, t_end, mask=None)` returning mean |error| over the filtered window. Include an example recommending agents replicate the verifier's evaluation window before declaring tuning complete.
  - change_summary: ['insert_after:applied_insert_after']
  - diff_stats: {'added_lines': 45, 'removed_lines': 0}
- `vehicle-dynamics/SKILL.md` diagnosed=True confidence=0.8
  - diagnosis: The skill defines safe_following_distance but does not prescribe the sign convention for distance_error, nor the recommended follow-mode control structure. Without a cascaded structure recommendation, agents implement single-loop distance-to-acceleration control that cannot drive steady-state error below 2m with modest gains. Guidance on consistent error definition (actual_distance - safe_following_distance) and on controller-state handling across mode transitions is missing.
  - repair: Add an 'ACC Follow Mode Control Architecture' section that: (1) defines distance_error = actual_distance - safe_following_distance (positive = too far, negative = too close); (2) prescribes the cascaded design — compute safe_distance = ego_speed*time_headway + min_gap, feed distance_error into a distance PID whose output is a speed adjustment added to lead_speed to form target_speed, then feed (target_speed - ego_speed) into the speed PID to produce acceleration; (3) notes that verifier tests mean |distance_error| <2m over sustained follow windows (e.g., 50-60s), so tuning should target well below 1m with margin; (4) documents that both PID integrators should be reset or seeded on mode transitions. Include a reference code snippet demonstrating the full cascade.
  - change_summary: ['append:applied_append']
  - diff_stats: {'added_lines': 56, 'removed_lines': 0}
- `yaml-config/SKILL.md` diagnosed=False confidence=n/a
  - diagnosis: 
  - repair: 
  - change_summary: []
  - diff_stats: {'added_lines': 0, 'removed_lines': 0}

## 3. 是否修复成功及原因
- comparable/pass: `True` / `True`
- skill_exposure_verified: `True`
- outcome_category: `repair_success`
- analysis: The method-skill run is comparable and passed the task verifier.

## 4. 修复时间及成本开销
- optimizer total tokens: `10121`
- optimizer duration sec: `15.466`
- baseline evaluation: `{'wall_time_sec': 501.1, 'cost_usd': None, 'provider_requests': 34, 'agent_iterations': 34, 'termination_reason': 'end_turn'}`
- method evaluation: `{'wall_time_sec': 1498.2, 'cost_usd': 0.9910255, 'provider_requests': 18, 'agent_iterations': 18, 'termination_reason': 'end_turn'}`
- known_total_cost_usd: `0.9910255`
