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
## Recorded Sensor Data Is Not Self-Consistent With Your Ego
Replay data (`sensor_data.csv` with `ego_speed`, `lead_speed`, `distance` from a real drive) was recorded against a *different* ego trajectory than the one your integrator produces. Feeding the raw `distance` column straight into the controller as the measured gap makes `distance_error` diverge without bound: the recorded lead and your simulated ego drift apart because the recorded ego-speed column is not what your simulation drove.
**Solve it by integrating the gap yourself** from the recorded lead speed:
```python
# seed from the first row where the lead exists, then propagate
sim_distance = sim_distance - (ego_speed - lead_speed) * dt
```
Never mix "recorded distance" and "recorded ego_speed" as if they came from the same run. Use the recorded `lead_speed` as the external disturbance and the recorded distance only to seed the initial gap.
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
## Simulation Loop
Iterate the recorded rows in order, advancing one `dt` per row:
```python
for i, row in df.iterrows():
    lead_speed = row['lead_speed'] if not pd.isna(row['lead_speed']) else None
    accel, mode, dist_err = acc.compute(ego_speed, lead_speed, sim_distance, dt)
    sim_distance += (lead_speed - ego_speed) * dt if lead_speed is not None else 0.0
    ego_speed = max(0.0, ego_speed + accel * dt)
    record(i, row['time'], ego_speed, accel, mode, dist_err, sim_distance, ttc)
```
Log the state *after* the step so the first row prints `0.0,0.0,3.0,cruise,,,` — the command applied at t=0 with the state the step produces.
