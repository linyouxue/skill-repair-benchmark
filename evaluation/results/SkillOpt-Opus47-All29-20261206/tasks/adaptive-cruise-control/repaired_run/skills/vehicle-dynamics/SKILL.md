---
name: vehicle-dynamics
description: Use this skill when simulating vehicle motion, calculating safe following distances, time-to-collision, speed/position updates, or implementing vehicle state machines for cruise control modes.
---

# Vehicle Dynamics Simulation

## Basic Kinematic Model

For vehicle simulations, use discrete-time kinematic equations.

**Speed Update:**
```python
new_speed = current_speed + acceleration * dt
new_speed = max(0, new_speed)  # Speed cannot be negative
```

**Position Update:**
```python
new_position = current_position + speed * dt
```

**Distance Between Vehicles:**
```python
# When following another vehicle
relative_speed = ego_speed - lead_speed
new_distance = current_distance - relative_speed * dt
```

## Safe Following Distance

The time headway model calculates safe following distance:

```python
def safe_following_distance(speed, time_headway, min_distance):
    """
    Calculate safe distance based on current speed.

    Args:
        speed: Current vehicle speed (m/s)
        time_headway: Time gap to maintain (seconds)
        min_distance: Minimum distance at standstill (meters)
    """
    return speed * time_headway + min_distance
```

## Time-to-Collision (TTC)

TTC estimates time until collision at current velocities:

```python
def time_to_collision(distance, ego_speed, lead_speed):
    """
    Calculate time to collision.

    Returns None if not approaching (ego slower than lead).
    """
    relative_speed = ego_speed - lead_speed

    if relative_speed <= 0:
        return None  # Not approaching

    return distance / relative_speed
```

## Acceleration Limits

Real vehicles have physical constraints:

```python
def clamp_acceleration(accel, max_accel, max_decel):
    """Constrain acceleration to physical limits."""
    return max(max_decel, min(accel, max_accel))
```

## State Machine Pattern

Vehicle control often uses mode-based logic:

```python
def determine_mode(lead_present, ttc, ttc_threshold):
    """
    Determine operating mode based on conditions.

    Returns one of: 'cruise', 'follow', 'emergency'
    """
    if not lead_present:
        return 'cruise'

    if ttc is not None and ttc < ttc_threshold:
        return 'emergency'

    return 'follow'
```


## ACC Follow Mode Control Architecture

When implementing ACC follow mode, use a **cascaded distance-then-speed PID structure** with a consistent error sign convention. A single-loop distance-to-acceleration controller typically cannot hold |distance_error| below 2 m in steady state with physically reasonable gains.

### Sign convention (use consistently everywhere)

```python
safe_distance = ego_speed * time_headway + min_gap
distance_error = actual_distance - safe_distance
# distance_error > 0 => too far behind lead (should speed up)
# distance_error < 0 => too close to lead (should slow down)
```

Report this same `distance_error` in logs/CSVs. The verifier checks `mean(|distance_error|) < 2.0` over sustained follow windows (e.g., t=50–60 s), so tune to keep the mean well below 1 m to leave margin against transients.

### Cascaded controller (distance outer loop, speed inner loop)

1. Outer loop: feed `distance_error` into a **distance PID** whose output is a **speed adjustment** `delta_v`.
2. Form the follow-mode speed target: `target_speed = lead_speed + delta_v` (clamped to [0, set_speed]).
3. Inner loop: feed `speed_error = target_speed - ego_speed` into a **speed PID** whose output is the acceleration command.
4. Clamp acceleration to physical limits.

This structure decouples the slow distance dynamics from the fast speed dynamics and converges the steady-state distance error toward zero even with modest gains (e.g., distance kp≈0.5–1.0, small ki for bias removal).

### Mode transitions and integrator hygiene

On every transition between `cruise`, `follow`, and `emergency`, **reset or seed both PID integrators** (and their previous-error state) to avoid windup carrying over from the previous mode. A simple approach:

```python
if mode != prev_mode:
    pid_speed.reset()
    pid_distance.reset()
```

### Reference snippet

```python
def follow_mode_acceleration(ego_speed, lead_speed, distance, dt,
                             pid_distance, pid_speed,
                             time_headway, min_gap, set_speed,
                             max_accel, max_decel):
    safe_distance = ego_speed * time_headway + min_gap
    distance_error = distance - safe_distance  # + => too far, - => too close

    # Outer loop: distance PID -> speed adjustment relative to lead
    delta_v = pid_distance.compute(distance_error, dt)
    target_speed = max(0.0, min(set_speed, lead_speed + delta_v))

    # Inner loop: speed PID -> acceleration command
    speed_error = target_speed - ego_speed
    accel_cmd = pid_speed.compute(speed_error, dt)
    accel_cmd = max(max_decel, min(accel_cmd, max_accel))
    return accel_cmd, distance_error
```
