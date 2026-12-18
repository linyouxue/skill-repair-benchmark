---
name: vehicle-dynamics
description: Use this skill when simulating vehicle motion, calculating safe following distances, time-to-collision, speed/position updates, or implementing vehicle state machines (cruise/follow/emergency) for cruise control modes.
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

Keep the `max(0, new_speed)` clamp for road cruise control — it prevents the ego from sliding
backwards after a long emergency braking phase. Remove it only if the scenario can genuinely reverse.

## Closing Speed and Duplicate `dt`

Every rate in a fixed-step simulation is multiplied by `dt` **once**. The two common defects that
make a loop look superficially plausible while never converging are:

1. **Double integration.** Multiplying a relative speed by `dt` twice (e.g. `distance -= rel * dt`
   where `rel` was itself already integrated, or mixing a step count with a time step) makes the
   closing rate orders of magnitude wrong.
2. **Endpoint kinematics.** Updating speed with `a*dt` while displacement uses the *final* speed
   (`v_new*dt`) over-states travel; the trapezoidal rule `d += 0.5*(v_old+v_new)*dt` is more accurate
   and keeps steady-state checks clean.

Sanity check any follower model against the trivial analytic case: constant closing speed, constant
`dt` — after *N* steps the gap must have shrunk by exactly `rel * N * dt`. If it does not, the model
is wrong and no amount of gain tuning will fix it.

## Where the Lead-Vehicle Gap Comes From (Log-Driven Simulations)

When lead data is supplied as a recorded log (`time, lead_speed, distance` sampled from real driving),
do not blindly feed the recorded `distance` column back in every step as the *current* gap. That log
was produced by a vehicle that drove its own way; your simulated ego does not reproduce that
trajectory, so the logged column is a **sensor snapshot**, not a closed-loop feedback path.

Choose one model deliberately and state it in the report:

- **Gap integrated from the lead speed profile** (the usual choice for a closed-loop simulation):
  seed the gap from the log when the lead is first detected, then propagate it each step from the
  relative motion, and drive the controller from the propagated gap.

  ```python
  if lead_detected:
      if not had_lead_before:          # discontinuity: seed from the recorded sensor value
          gap = logged_distance
      else:
          gap += (lead_speed - ego_speed) * dt
  ```

- **Gap read from the log every step** (open-loop replay): the ego cannot influence the gap, so
  distance-following metrics describe the log's driver rather than the controller. Valid only when
  the task explicitly says the recorded distance is authoritative.

Whichever model is used, the simulator must *detect* a lead appearing and disappearing mid-run (rows
with empty/NaN lead fields). Seed on the rising edge, drop the state on the falling edge, and reset
the controllers across that edge (see `pid-controller`).

Empty cells often change representation after a CSV round trip: a missing value may come back as
`None`, `NaN`, `nan`, or `''`. Normalise once, right after loading, and hand the controller a plain
`None` for "no lead" so `if lead_speed is None` checks downstream behave identically every run.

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

Decide explicitly **which speed** the term uses — ego speed (what the headway law means and what the
`min_distance` floor protects) or the lead's speed (a variant that anticipates a stable gap in steady
following) — and keep the same choice in both the controller and the metric scoring. Mixing the two
makes the reported distance error meaningless.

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

    return max(distance, 0.0) / relative_speed
```

Per-step TTC is often part of the required output; log the value the controller itself used,
computed from the same gap and speeds as the decision, rather than recomputing it separately, so the
tables and the mode column cannot disagree. Emit the empty value (`None`) whenever TTC is undefined
— never a large sentinel — and follow the empty convention the task's example output shows for the
columns it leaves blank.

## Acceleration Limits

Real vehicles have physical constraints:

```python
def clamp_acceleration(accel, max_accel, max_decel):
    """Constrain acceleration to physical limits."""
    return max(max_decel, min(accel, max_accel))
```

Clamp **both** inside the controller (so the PID's internal state sees a command that can actually be
executed) and again in the integrator (defensive: a caller may hand you an already-clamped value).
Units matter: if one limit is recorded as a magnitude and another as a signed number (`-8.0`), or as
"positive means deceleration", normalise to one signed convention when the config is loaded.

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

Details that are easy to get subtly wrong:

- **The mode string is part of the contract.** Any requirement to report a mode per step (a results
  column, a report section) means the emitted string must be the literal the task asks for. If the
  expected output shows `cruise` / `follow` / `emergency`, use those exact spellings in the
  controller's return value and in every file that records them; a record function that renames the
  modes silently breaks the contract.
- **Order the tests so the safety mode wins.** Emergency is a superset condition of follow: test it
  before the nominal mode. A lead present with `TTC is None` (lead pulling away) is still `follow`.
- **Report the mode that was actually applied this step** — the one that produced the command in the
  same row.
- **Reset on transitions** as described in `pid-controller`; a stale integrator across a
  cruise -> follow edge produces a first-step command that looks like a bug.
- **A hard-braking lead needs a maximum-deceleration fallback.** Exercise the emergency branch:
  confirm it reaches the deceleration limit and leaves a positive, physically sensible gap at the
  closest approach of the scenario being simulated.

## Supporting Files

- `reference/acc_core.py` — a complete, instance-free `PIDController` / `AdaptiveCruiseControl` pair
  plus a log-driven simulation loop (gap seeding, mode handling, empty-value conventions) with no
  scenario numbers baked in.
