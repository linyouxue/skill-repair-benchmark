# MPC Design for Multi-Section R2R Tension Control

## Purpose
Provide a reusable, checkpointed workflow for designing and validating a Model Predictive / LQR-style tension controller on a multi-section Roll-to-Roll simulator, with Q/R tuning grounded in the simulator's measurement noise rather than fixed heuristics.

## When to Use
Use when the task is: given a fixed R2R simulator module, derive a linearized state-space model at a reference operating point, design an MPC/LQR controller for a tension step/disturbance event, run a closed-loop simulation of at least the required horizon, and emit controller_params.json, control_log.json, and metrics.json that must satisfy explicit numeric thresholds. Do not use for pure plant modeling tasks with no controller deliverable, or when the simulator is user-modifiable.

## Procedure
- Discover simulator contract. Read the simulator module and its config to extract: dt, number of sections n, reference tensions T_ref, reference velocities v_ref, measurement noise_std per channel, actuator limits, and the disturbance schedule (which section changes when, to what value). Do not modify the simulator.
- Linearize at the stated reference. Build continuous A_c, B_c from the dynamics evaluated at (T_ref, v_ref). State vector order must match the log schema (tensions then velocities, size 2n).
- Discretize before control design. Convert (A_c, B_c) to discrete (A_d, B_d) using dt from the simulator (e.g., zero-order hold). All subsequent LQR/MPC math must use the discrete model and solve_discrete_are, not solve_continuous_are.
- Tune Q and R with a noise-aware rule, not fixed ratios.
- Weight tensions much more than velocities: q_T chosen so tension tracking dominates; q_v chosen small enough that K_v * noise_std stays well below a small fraction (e.g., < 10%) of actuator range.
- Avoid any scaling of the form q_v proportional to 1/v_ref^2 when noise_std is comparable to v_ref; this inflates velocity gains and amplifies noise.
- Start with R as a scaled identity; increase R first if torques are noisy, before touching Q.
- Checkpoint: Validate gains vs noise. Compute K_lqr from the discrete ARE. Print per-column max |K| for tension and velocity blocks. Estimate injected torque noise = max|K| * noise_std. If this estimate exceeds a small fraction of torque authority, increase R or decrease q_v and recompute. Repeat until the check passes before simulating.
- Choose horizon N in a bounded range (e.g., 5 to 20 for dt around 0.01 s) and prefer the smallest N that keeps closed-loop response smooth; use K_lqr as the terminal gain and the discrete ARE solution P as terminal cost for stability.
- Run closed-loop simulation for at least the required duration (>= 5 s or task-specified), through the disturbance event, logging time, tensions, velocities, control_inputs, and references at each step.
- Compute metrics against the task's declared definitions: steady_state_error as mean |T - T_ref| over the final steady window using references from the simulator config; settling_time using a fixed +/-2% band around T_ref unless the task explicitly specifies otherwise; max_tension and min_tension over the full log.
- Checkpoint: Validate outputs. Reload controller_params.json, control_log.json, metrics.json and assert: shapes (A 2n x 2n, B 2n x n, K n x 2n, Q_diag 2n, R_diag n), horizon_N in declared range, log spans the required duration, and each metric satisfies its declared threshold. If any assertion fails, re-tune; do not relax the metric definition.

## Constraints / Pitfalls
- Never modify the simulator or redefine performance metrics (band, window, reference source) to make numbers pass. Metric definitions come from the task, not the agent.
- Use solve_discrete_are on the discretized model; mixing continuous ARE with discrete simulation is a silent bug.
- Do not hard-code Q_velocity = 0.1 / v_ref^2 or similar reference-scaled heuristics; tune q_v against measurement noise and verify K norms before simulating.
- If oscillation persists, first increase R or add a light measurement filter consistent with the simulator's output; only then revisit Q. Do not raise q_v to chase velocity tracking.
- Diagnose per-section before global retuning: identify which T_i violates which threshold and when, so repairs target the responsible weights rather than globally stiffening the controller.
- Treat T_ref and v_ref as discovered values from the simulator config, not literals copied from examples; the same skill must work if sections, references, or noise change.