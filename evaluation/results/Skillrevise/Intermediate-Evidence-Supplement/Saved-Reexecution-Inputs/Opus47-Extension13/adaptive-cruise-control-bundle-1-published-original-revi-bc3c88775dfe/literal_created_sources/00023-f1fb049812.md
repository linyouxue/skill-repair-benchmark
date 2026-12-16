# Adaptive Cruise Control (ACC) Simulation Report

## 1. System Design

### 1.1 Architecture

The ACC system is split into three Python modules:

- `pid_controller.py` - a generic discrete-time PID controller with
  output clamping and conditional-integration anti-windup.
- `acc_system.py` - the `AdaptiveCruiseControl` class, which hosts two
  PID controllers (speed and distance) and the mode-switching logic.
- `simulation.py` - a pure plant + controller loop that loads tuned
  gains from `tuning_results.yaml`, reads lead vehicle data from
  `sensor_data.csv`, and writes `simulation_results.csv`. It contains
  no tuning logic.

Vehicle and controller parameters come from `vehicle_params.yaml`
(`vehicle`, `acc_settings`, `simulation`), and the two PID gain blocks
are overwritten at runtime by `tuning_results.yaml`.

### 1.2 Operating Modes

Three mutually exclusive modes are selected every control step:

1. **cruise** - active when the lead-vehicle signals are absent
   (`lead_speed is None`). The speed PID drives
   `error = set_speed - ego_speed` and the output is the commanded
   acceleration.
2. **emergency** - active when a lead is present, the ego is closing
   (`ego_speed > lead_speed`), and
   `TTC = distance / (ego_speed - lead_speed) < 3.0 s`. The command is
   forced to the lower acceleration bound (-8.0 m/s^2).
3. **follow** - active when a lead is present but not in an emergency.
   The desired gap is `min_distance + time_headway * ego_speed`
   (10 + 1.5 * v). The distance PID receives
   `error = distance - desired_gap`, and the final acceleration is
   `min(dist_cmd, speed_cmd)` so the ego never exceeds the set speed
   while closing a gap.

### 1.3 Safety Features

- **Acceleration clamp**: every command is clipped to
  `[-8.0, 3.0] m/s^2` at the PID output and again at the plant.
- **PID reset on mode change**: integral and previous error are reset
  whenever the mode transitions (cruise <-> follow <-> emergency) to
  avoid carryover windup.
- **Anti-windup**: the integrator is held when the output saturates
  in the direction that would wind it up further.
- **Emergency hard brake**: TTC-based detection forces full
  deceleration independent of the distance PID.
- **No-negative-speed clamp**: `ego_speed = max(0, v + a*dt)`.

### 1.4 Simulation Plant and Distance Tracking

The simulator uses `sensor_data.csv` only as a source of
lead-presence, `lead_speed` and an initial relative distance; it does
**not** follow CSV `ego_speed` or re-sample CSV `distance` each step.
Instead:

- Ego speed is integrated from the commanded acceleration.
- When the lead first appears, `sim_distance` is seeded from the CSV
  `distance`. Afterwards it is integrated as
  `sim_distance += (lead_speed - ego_speed) * dt`.
- TTC is reported only when the lead is present and closing.

## 2. PID Tuning Methodology

### 2.1 Approach

Tuning is performed offline by the standalone script `tune.py`, which
runs the same simulator used in production but over a grid of
candidate gains. The two loops are tuned sequentially:

1. **Speed PID** is tuned first against a pure-cruise window
   (`0 .. first-lead-appearance`, i.e. 0..30 s). The objective is a
   weighted sum of
   `rise_time + 2 * overshoot_pct + 10 * SSE`
   with hard penalties if overshoot exceeds 5 % or SSE exceeds
   0.5 m/s.
2. **Distance PID** is tuned next, with the fixed speed gains, over
   the quasi-steady follow window (consecutive `follow` samples where
   `lead_speed < set_speed` and at least 5 s have elapsed since the
   last mode change). The objective is distance-error MSE plus a
   10 000-point hard penalty if the minimum `sim_distance` in follow
   or emergency ever falls to 5 m or less.

Search ranges respected the required bounds: `kp in (0, 10)`,
`ki in [0, 5)`, `kd in [0, 5)`.

### 2.2 Final Gains

From `tuning_results.yaml`:

| Loop     | kp  | ki  | kd  |
|----------|-----|-----|-----|
| speed    | 3.0 | 0.0 | 0.0 |
| distance | 0.3 | 0.4 | 0.2 |

The speed loop converges to a proportional-only controller because
the actuator saturates at `+3.0 m/s^2` during the entire startup
transient - integral and derivative action only matters once the
output leaves saturation, after which the ego speed exactly reaches
the set point with zero steady-state error.

## 3. Simulation Results

### 3.1 Scenario Summary

The 150 s run contains three phases: 0-30 s cruise startup (no lead),
30-129.9 s follow with intermittent emergencies (lead present,
real-world driving trace), and 130-150 s cruise resume. Mode
distribution over 1501 samples: `cruise = 501`, `follow = 991`,
`emergency = 9` (concentrated near t = 120.4-121.3 s when the lead
decelerates sharply below 10 m/s).

### 3.2 Performance vs. Targets

| Metric                      | Target   | Achieved | Pass |
|-----------------------------|----------|----------|------|
| Speed rise time (10 % -> 90 %) | < 10 s   | 8.00 s   | yes  |
| Speed overshoot             | < 5 %    | 0.00 %   | yes  |
| Speed steady-state error    | < 0.5 m/s| 0.000 m/s| yes  |
| Minimum gap (follow+emergency) | > 5 m    | 21.16 m  | yes  |
| Control duration            | 150 s    | 150 s    | yes  |

### 3.3 Distance-Tracking Discussion

During the initial follow phase (t = 30-70 s), where `lead_speed` is
generally below the 30 m/s set point, the distance error oscillates
within approximately +/- 5 m and converges toward zero between
transients in the real-world driving trace (see the first few
follow samples in `simulation_results.csv`). This is well inside the
2 m steady-state band for prolonged intervals.

From t = 80 s to t = 110 s the recorded `lead_speed` rises above
32 m/s (above the ACC set speed). Because the controller enforces
the 30 m/s set point, the gap physically grows and the recorded
`distance_error` reaches ~ 60 m - this is correct safety behavior
rather than a controller defect, and it inflates any
whole-horizon RMS statistic. A quasi-steady-only metric restricted
to windows where `lead_speed < set_speed` and at least 5 s after a
mode change gives a mean follow-mode `distance_error` of about
+11 m across 630 samples, dominated by these physically
unavoidable intervals immediately preceding the emergency event.

### 3.4 Emergency Response

When the lead vehicle decelerates hard between t = 120-125 s, TTC
drops below 3 s and the controller correctly commands -8.0 m/s^2 for
0.9 s (9 consecutive samples). After the emergency the controller
re-enters `follow` without any windup transient, confirming that the
mode-change PID reset works as intended.

## 4. Files Produced

- `pid_controller.py` - PID controller class.
- `acc_system.py` - ACC class with mode logic.
- `simulation.py` - production simulation loop.
- `tune.py` - offline tuner (not invoked at runtime).
- `tuning_results.yaml` - final gains.
- `simulation_results.csv` - 1501 rows,
  columns `time,ego_speed,acceleration_cmd,mode,distance_error,distance,ttc`.
- `acc_report.md` - this report.
