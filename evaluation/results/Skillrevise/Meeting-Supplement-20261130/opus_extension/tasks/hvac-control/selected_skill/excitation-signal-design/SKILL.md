# HVAC Control Identification And Tuning Pipeline

## Purpose
Deliver an end-to-end system-identification and closed-loop control workflow for a first-order thermal plant exposed through a provided simulator, producing exactly the JSON artifacts the verifier expects with matching schemas and locations.

## When to Use
Tasks that require calibrating a simulated plant, estimating first-order parameters, tuning a PID/IMC controller, running closed-loop control to a setpoint, and emitting multiple named JSON artifacts with example schemas.

## Procedure
- Discover: Read the task prompt for exact artifact filenames, example schemas, thresholds, and the working directory. Open the provided simulator file and identify its init/reset/step API and the exact field names it returns (e.g., temperature vs output, heater_power vs input). Record these before writing code.
- Calibrate: Run a step test from steady state using a moderate heater input. Ensure duration >= 30s and >= 20 samples (use the task-stated minimums, not generic ID heuristics). Save as calibration_log.json using the exact keys from the task example (phase, heater_power_test, data[].time/temperature/heater_power).
- Estimate: Fit y(t) = y0 + K*u*(1 - exp(-t/tau)) by nonlinear least squares on the calibration data. Compute r_squared and fitting_error. If r_squared is low, extend the step duration or adjust amplitude and repeat. Write estimated_params.json with keys K, tau, r_squared, fitting_error.
- Tune: Compute PI/PID gains from (K, tau) using an IMC rule (e.g., Kp = tau/(K*lambda), Ki = Kp/tau) and pick lambda to meet the task overshoot/settling targets. Write tuned_gains.json with keys Kp, Ki, Kd, lambda.
- Control: Run closed-loop simulation to the setpoint for at least the required control duration. Log each sample with keys time, temperature, setpoint, heater_power, error into control_log.json alongside phase and setpoint.
- Metrics: From control_log, compute rise_time, overshoot (fraction, not percent, matching example), settling_time (within tolerance of setpoint), steady_state_error, max_temp. Write metrics.json.
- Verify (anchor): Reload every artifact with a JSON parser; assert required keys exist, data arrays are non-empty, calibration has >=20 points over >=30s, control has duration >=150s, and numeric thresholds (SSE<0.5, settling<120s, overshoot<10%, max_temp<30) are satisfied. If any check fails, retune or rerun before finalizing.

## Constraints / Pitfalls
- Do not rename, add, or drop keys shown in the task example schemas; mirror them verbatim including units/convention (e.g., overshoot as a fraction if example shows 0.05).
- Do not hard-code simulator field names; discover them from the actual simulator file. Map simulator fields to the required JSON keys explicitly.
- Write artifacts to the working directory implied by the task (relative filenames as listed); do not silently relocate to a home or temp directory. Confirm each file is readable at its exact relative path before claiming completion.
- Never report success based on in-memory metrics alone; always reload files from disk and recompute checks.
- If overshoot exceeds target, increase IMC lambda; if settling too slow, decrease lambda; if steady-state error persists, verify Ki is nonzero and integral is not clamped.
- Keep the controller output saturated to 0-100% heater power to match stated actuator limits.