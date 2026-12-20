---
name: vehicle-dynamics
description: Use this skill when simulating vehicle motion, separating command-coupled state from recorded input channels, computing following distances, time-to-collision, mode state machines, or limiting actuator commands.
---

# Vehicle Dynamics Simulation

## Classify Channels Before Writing the Simulation Loop

The class of a channel is a property of the task contract, not of the physics and
not of the input file's column names. The contract states which columns are
recorded inputs and which the model must produce; that statement settles the
class and no heuristic overrides it.

- **INPUT** — the contract records it. Read it per row; the simulation tracks
  it and never advances it.
- **STATE** — the contract does not record it. Integrate it from its rate law
  and seed it once from the first observed value.
- **DERIVED** — a function of the two above, computed at its own row.

```python
def classify(output_columns, contract, input_columns):
    """The contract names recorded inputs; coupling only fills the gaps."""
    return {c: ('DERIVED' if c in DERIVED_NAMES
                else 'INPUT' if contract.records(c)      # contract wins
                else 'STATE' if c not in input_columns
                else 'STATE' if contract.produced(c)
                else 'INPUT')
            for c in output_columns}
# A recorded column that is ALSO physically command-coupled stays INPUT:
# the model is asked to track that channel, not to generate it.
```

Write the class and its one-line reason into the source file. When a coupling
argument and the contract disagree, the contract governs and the disagreement is
logged — resolving it in the code's favour is how a correct classification gets
inverted by a plausible-sounding physics story.

Read references/recorded-input-vs-simulated-state.md when an output channel also
appears as an input column, or when a coupling argument would move a column the
contract records.
Skip when every channel is either named by the contract with no ambiguity, or
generated from initial conditions with no same-named input column.

## Basic Kinematic Model

```python
new_speed = max(0.0, current_speed + acceleration * dt)
delta = lead_speed - ego_speed
new_gap = current_gap + delta * dt       # STATE channels only
```

The gap update runs for a channel classified STATE. A same-named input column is
not what decides that — the contract is, and an input column may exist while the
contract still says the loop produces the channel.

## Safe Following Distance

```python
def safe_following_distance(speed, time_headway, min_distance):
    """Target gap based on current speed."""
    return speed * time_headway + min_distance
```

Compute target and tracking error from the same channel instance, so the
comparison never crosses two sources that were classified differently. When the
target the loop must reach and the band its output can command are read from two
different derivations, compare them numerically once — a target outside the
reachable correction is an architecture problem, not a tuning one.

## Time-to-Collision (TTC)

```python
def time_to_collision(gap, ego_speed, lead_speed):
    """Returns None if not approaching (ego slower than lead)."""
    relative_speed = ego_speed - lead_speed
    if relative_speed <= 0:
        return None
    return gap / relative_speed
```

TTC built from two channels is only meaningful when both describe the *same
drive*: a recorded lead series composed with a commanded ego series produces a
relative speed with no physical referent.

## Acceleration Limits

Clamp magnitude, rate-limit the approach to a limit, and bound how long the
limit may be held: a command at the extreme is admitted only while the quantity
that justifies it stays in an emergency condition.

```python
def clamp_acceleration(accel, max_accel, max_decel, prev_accel=None, dt=None):
    accel = max(max_decel, min(accel, max_accel))
    if prev_accel is not None and dt:
        step = MAX_JERK * dt              # actuator rate limit
        accel = max(prev_accel - step, min(accel, prev_accel + step))
    return accel

def limit_is_sanctioned(accel, max_accel, max_decel, distance, ref_gap, ttc):
    at_limit = accel <= max_decel + TOL or accel >= max_accel - TOL
    emergency = (distance < ref_gap) or (ttc is not None and ttc < TTC_EMERGENCY)
    return not at_limit or emergency or distance < 1.5 * ref_gap
```

A ramp does not fix a step that never ends: the sustained case is the failure
mode, and a limit held outside its emergency condition is a wrong-signed or
wrong-channel outer error, not a gain problem. Cross-link to `pid-controller`'s
anti-windup diagnosis for the saturated-error verdict.

Every band a check is stated against is frozen against observed behaviour,
including clamps outside this section whose output a check consumes. A firing
check changes the design, never the band — widening an emergency threshold or a
speed-correction clamp to admit the observed offset makes the check green and
leaves the design unchanged.

Read references/acceleration-limits.md when a mode can demand the extreme
command, or when braking or acceleration is held near a limit for more than a
step or two.
Skip when the command never approaches its limit, or the limit is applied only
as a brief clamp inside a proportional response.

## State Machine Pattern

```python
def determine_mode(lead_present, ttc, ttc_threshold):
    """Returns one of: 'cruise', 'follow', 'emergency'."""
    if not lead_present:
        return 'cruise'
    if ttc is not None and ttc < ttc_threshold:
        return 'emergency'
    return 'follow'
```

A mode transition is a change of gains and targets, not a fresh episode: the
system state and every accumulated integral carry across it. Modes inherit all
upstream channels, so build `ttc` from the same gap instance the deliverable
reports.

## Common Pitfalls

- **Letting the coupling heuristic overrule the contract's channel class**:
  provenance alone and physics alone are both wrong bids. A same-named input
  column does not make a channel INPUT, and a plausible coupling chain does not
  make a recorded channel STATE. The same header can carry the opposite class
  across two tasks; read which one the contract names.
- **A read-back without a threshold, or of a quantity the suspect code made**:
  a sign check passes vacuously while a magnitude is absurd, and an internal
  attribute (`*.gap`, `*.integral`) cannot disagree with the code under
  suspicion. Compare against an independent record, with numeric bands.
- **Proof by comment**: a docstring or comment asserting the mechanism the code
  does not perform. State the mechanism as an executable assertion in the same
  edit as the prose.
- **Symptom patches inside a wrong model**: seeding, sign, gating, "bumpless"
  transfer terms, and widened clamps all shape a loop whose channel is
  misclassified or whose cascade cannot reach its target; each patch makes the
  output smoother and none makes it right.
