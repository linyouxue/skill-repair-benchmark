# ACC PID Implementation Workflow

## Purpose
Guide end-to-end implementation of an Adaptive Cruise Control (ACC) simulation built around a PID controller: produce PID + ACC + simulation modules, tune gains offline, and emit the exact artifact set (YAML gains, 1501-row CSV, Markdown report) that a verifier can check against the declared schema.

## When to Use
Fires only for ACC-style tasks that require: a PID module, an ACC mode-switching controller (cruise/follow/emergency), an offline tuning step writing gains to YAML, and a fixed-schema simulation CSV plus report. Do not use for generic PID theory questions or other control problems without this artifact contract.

## Procedure
- Discover the environment before coding. Read `vehicle_params.yaml` to learn config structure (e.g., `acc_settings.set_speed`, accel limits, headway, min_gap, TTC threshold, dt). Peek at `sensor_data.csv` header and first/last rows to confirm columns `time,ego_speed,lead_speed,distance` and row count (expect 1501 at 0.1s). Treat `lead_speed` and `distance` as lead-presence signals; treat CSV `ego_speed`/`distance` as reference data, not as simulator inputs each step.
- Implement `pid_controller.py` with class `PIDController(kp, ki, kd)` exposing `reset()` and `compute(error, dt) -> float`. Use discrete integral and finite-difference derivative with a `dt>0` guard. Expose optional output clamp and conditional-integration anti-windup (skip integration when output saturates and error pushes further into saturation).
- Implement `acc_system.py` with class `AdaptiveCruiseControl(config)` and `compute(ego_speed, lead_speed, distance, dt) -> (acceleration_cmd, mode, distance_error)`. Mode rules:
- `cruise` when `lead_speed is None` (or distance unavailable): speed PID on `set_speed - ego_speed`.
- `emergency` when `lead_speed is not None` and `TTC = distance / max(ego_speed - lead_speed, eps) < 3.0s` with closing: command `-8.0` (lower accel bound).
- `follow` otherwise: desired gap = `min_gap + time_headway * ego_speed`; feed `distance - desired_gap` to the distance PID; final accel is min of distance-PID output and speed-PID output (so neither overshoots set speed). Clamp final accel to `[-8.0, 3.0]`. Reset BOTH PIDs on any mode transition. Return `distance_error = distance - desired_gap` only when a lead is present; otherwise `None`.
- Implement `simulation.py` as a pure plant + controller loop (no tuning). Load gains from `tuning_results.yaml`. Initialize `ego_speed=0.0`. For each row of `sensor_data.csv`:
- Determine lead presence from the CSV row (lead_speed/distance not null/NaN).
- Maintain an internal `sim_distance`: when a lead first appears, initialize `sim_distance` from the CSV distance at that instant; thereafter integrate `sim_distance += (lead_speed - ego_speed) * dt`. Do NOT overwrite with CSV distance each step.
- Call ACC.compute, then integrate plant: `ego_speed = max(0, ego_speed + accel * dt)`.
- Compute TTC only when lead present and closing.
- Append row: `time, ego_speed, acceleration_cmd, mode, distance_error, sim_distance, ttc`. For cruise rows, write empty strings (not NaN, not None) for distance_error/distance/ttc.
- Build a standalone tuner (separate script or guarded block) that writes `tuning_results.yaml`. Scoring rubric:
- Speed PID: score only over the pure-cruise window (t=0..first-lead-appearance, or 0..30s if no lead that early). Objective = weighted sum of rise_time, overshoot, and |steady_state_error|.
- Distance PID: score only over the quasi-steady follow window (consecutive `follow` samples where `lead_speed < set_speed` and at least 5s have elapsed since the last mode change). Objective = distance SSE plus a hard penalty if min `sim_distance` <= 5m anywhere in follow+emergency. Constrain search to `kp in (0,10)`, `ki in [0,5)`, `kd in [0,5)`. Write the two blocks exactly as `pid_speed:` and `pid_distance:` with kp/ki/kd keys.
- Generate `acc_report.md` with sections: System design (architecture, three modes, safety: accel clamp, mode-reset, emergency TTC), PID tuning methodology and final gains, Simulation results vs. targets (rise time, overshoot, SSE, min distance).
- Post-write validation anchor. Reload every artifact and assert before finishing:
- `simulation_results.csv`: exactly 1501 data rows; header equals `time,ego_speed,acceleration_cmd,mode,distance_error,distance,ttc`; first data row equals `0.0,0.0,3.0,cruise,,,`; cruise-mode rows have three trailing empty fields (not `NaN`/`None`); `mode` only in {cruise, follow, emergency}.
- `tuning_results.yaml`: both blocks present, gains within declared ranges.
- All six files exist at the task-declared relative paths. If any assertion fails, fix the generator and regenerate; do not rename paths.

## Constraints / Pitfalls
- Do NOT embed auto-tuning inside `simulation.py`; it must only load gains from YAML.
- Do NOT use CSV `ego_speed` as a simulator input, and do NOT read CSV `distance` as the live distance each step after the lead appears; integrate `sim_distance` from relative velocity instead.
- Clamp acceleration in BOTH the PID output and the plant update to `[-8.0, 3.0]`; apply conditional-integration anti-windup.
- Reset PID integral and prev_error on every mode transition to avoid carryover windup.
- Emit empty strings (`,,`) for distance_error/distance/ttc on cruise rows; never `NaN`, `None`, or `null`. Keep column order fixed.
- Keep numeric formatting consistent (e.g., one-decimal time, reasonable rounding for floats) and ensure exactly 1501 rows from t=0.0 to t=150.0 inclusive.
- Use only printable ASCII in all written files; no smart quotes or non-ASCII symbols.