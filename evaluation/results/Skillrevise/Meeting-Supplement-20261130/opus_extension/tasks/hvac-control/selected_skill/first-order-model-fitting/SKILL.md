# Identify-Then-Control Pipeline For First-Order Plants

## Purpose
Guide an agent through a four-stage closed-loop control task: run a calibration step test on an unknown first-order plant, fit K and tau, synthesize PI(D) gains, run closed-loop control to a setpoint, and emit the exact JSON artifacts the verifier expects. Emphasizes environment discovery, canonical metric definitions, and post-write schema validation.

## When to Use
Task family: given a simulator module plus target setpoint and performance thresholds (steady-state error, settling time, overshoot, duration, max value), produce calibration_log, estimated_params, tuned_gains, control_log, and metrics artifacts. Use whenever the task describes a first-order-like plant (thermal, level, concentration) and lists explicit artifact names and threshold constraints.

## Procedure
- Discover environment and contract.
- List the working directory; locate the simulator file named in the task (e.g., hvac_simulator.py) and read its public API (step function, sampling period, power range, noise).
- Extract from the task instruction: setpoint, each threshold (steady-state error, settling time, overshoot %, duration, max value), input range, noise level, and every required output filename.
- Write all artifacts relative to the current working directory using the exact filenames given in the task. Do not invent subdirectories or absolute paths unless the task specifies them.
- Calibration step test -> calibration_log.json.
- Record baseline with heater at 0 for a few samples, then apply one constant step (typically 40-60% of max input) for at least 30 seconds, sampling densely enough to yield >= 20 data points.
- Schema: {"phase": "calibration", "heater_power_test": <float>, "data": [{"time": <float s>, "temperature": <float>, "heater_power": <float>}, ...]}. Time starts at 0.0 at the first sample.
- Parameter estimation -> estimated_params.json.
- Fit y(t) = y0 + K * u * (1 - exp(-(t - t_step)/tau)) to the post-step rising portion using nonlinear least squares. Use the observed baseline mean as y0 and the applied step as u.
- Compute r_squared = 1 - SS_res/SS_tot and fitting_error = sqrt(mean(residuals^2)).
- Schema: {"K": <float>, "tau": <float>, "r_squared": <float>, "fitting_error": <float>}. If r_squared < 0.9, repeat calibration with a cleaner step or longer horizon before proceeding.
- Controller tuning -> tuned_gains.json.
- Use IMC/lambda tuning for a first-order plant: choose closed-loop time constant lambda ~ max(tau/3, 0.5 * target_settling_time / 4). Then Kp = tau / (K * lambda), Ki = Kp / tau, Kd = 0.
- Schema: {"Kp": <float>, "Ki": <float>, "Kd": <float>, "lambda": <float>}.
- Closed-loop control -> control_log.json.
- Run for at least the task-declared minimum duration. At each sample compute error = setpoint - temperature, update PI(D) with anti-windup, clamp output to the declared input range, and log every sample.
- Schema: {"phase": "control", "setpoint": <float>, "data": [{"time": <float s>, "temperature": <float>, "setpoint": <float>, "heater_power": <float>, "error": <float>}, ...]}. Time in control_log may be absolute (continuing from calibration end) or reset to 0; match the simulator's clock convention consistently.
- Metrics -> metrics.json. Use canonical definitions aligned with the stated thresholds:
- rise_time: time from control start until temperature first reaches 90% of (setpoint - initial_temperature) above initial.
- overshoot: max(0, (max_temp - setpoint) / (setpoint - initial_temperature)); reported as a fraction (threshold 10% means < 0.10).
- settling_time: smallest t such that |temperature(s) - setpoint| <= 0.5 C (or the task's steady-state tolerance) for all s >= t within the run.
- steady_state_error: mean(|temperature - setpoint|) over the final 20% of the control horizon.
- max_temp: maximum temperature observed during control.
- Schema: {"rise_time": <float>, "overshoot": <float>, "settling_time": <float>, "steady_state_error": <float>, "max_temp": <float>}.
- Post-write validation (execution anchor).
- Reload each of the five JSON files, assert required keys exist with correct types and non-empty data arrays, and recompute metrics from control_log to confirm they equal the values written to metrics.json.
- Print "SCHEMA OK <filename>" for each. If any key, type, or path check fails, fix and rewrite before declaring done.

## Constraints / Pitfalls
- Do not hard-code absolute paths (e.g., /root/). Resolve output locations from the task instruction and current working directory.
- Do not invent metric formulas: use the canonical definitions above; overshoot must be a fraction, not a percentage, unless the task explicitly says otherwise.
- Do not report success based solely on internal checks; the post-write schema/recompute step is mandatory.
- Keep calibration input within the declared actuator range and avoid driving the plant past the max-value threshold during the step test.
- Preserve all five artifact filenames exactly as given; missing or renamed files cause silent verifier failure.
- If fitting R^2 is low or tau is non-physical (negative, or >> horizon), re-run calibration with a longer or cleaner step before tuning.