# Anti-Windup Band Scope in Cascaded Loops

Trigger: two or more controllers are chained (one loop's output becomes the
setpoint of another), a single controller's saturation flag is read by more
than one loop, a standing error survives gain changes, or the command sits at
its limit for more than a step or two.

## Why the band must match the command

Conditional integration assumes the saturation test answers "is this loop
demanding more than its actuator can deliver". That question is only meaningful
when the loop's output *is* the actuator command. In a cascade the outer loop
commands a setpoint — a speed, a gap, a target rate — and its output range is
much narrower than the actuator's. Gating the outer integrator on the actuator's
saturation flag means the outer integrator is switched off whenever the inner
loop saturates, which is exactly when the outer loop is accumulating the error
it needs to correct.

## Wiring the bands

```python
class Loop:
    def __init__(self, pid, band, commands_actuator, downstream=None):
        self.pid = pid
        self.band = band                    # (min, max) of THIS loop's output
        self.commands_actuator = commands_actuator
        self.downstream = downstream
        self.resets = 0                     # count caller-side state wipes

    def saturation_band(self):
        if self.commands_actuator:
            return self.band                # inner loop: its own actuator band
        if self.downstream and self.downstream.is_saturated():
            return self.band                # outer: own band, tightened
        return self.band

    def warm_reset(self):
        """Every call site is a suspected integrator wipe; count it."""
        self.resets += 1
        self.pid.reset()

    def step(self, error, dt):
        out = self.pid.compute(error, dt)
        if self._allow_integration(out):
            self.pid.integral += error * dt   # accumulate under condition only
        return out

    def _allow_integration(self, out):
        lo, hi = self.saturation_band()
        return lo < out < hi
```

Note the ordering bug this shape avoids: `compute()` must not unconditionally
accumulate the integral and then have the caller decide whether it "should
have". Accumulation happens inside the conditional, not before it.

## Runtime branch — gated, wiped, pegged, authority-limited, or tunable?

Five mechanisms produce a residual that does not fall. They need different
remedies, so the diagnosis is a five-way branch, ordered so the cheapest
structural check comes first. The fourth is the newest and the subtlest: the
command is not at the actuator limit (so the peg test does not fire) and the
integrator is moving (so the frozen test does not fire), yet the residual cannot
fall because the loop's *own* output band is narrower than the error it must
null.

```python
PEG_MIN_S, PEG_RATIO = 1.0, 1.5
AUTHORITY_TOL = 0.0

def authority_reach(band, direction=+1):
    """Largest correction this loop's own clamp permits, in its units."""
    low, high = band
    return (high - 0.0) if direction > 0 else (0.0 - low)

def diagnose_residual(loop, history, gain_variants, state=None,
                      standing_error=None, direction=+1):
    """Decide whether a standing error is structural or a tuning problem."""
    residuals = [abs(h['error']) for h in history[-N:]]
    trend = residuals[-1] - residuals[0]
    int_movement = abs(history[-1]['integral'] - history[0]['integral'])
    frozen = trend > -TOL and int_movement < INT_TOL

    # Branch A first: a caller-side reset() explains a frozen integral without
    # any saturation question, and no band fix can undo it.
    if loop.resets > 0:
        return 'reset-in-loop', (
            f"reset() called {loop.resets}x during the segment; integrator was "
            f"destroyed, not gated — delete the call at the site")

    # Branch B: the command is held at its limit while nothing justifies it.
    # Saturated-and-standing is not frozen: the integral may be moving fine.
    if state and state['hold_s'] > PEG_MIN_S:
        justified = (state['distance'] < state['ref_gap']
                     or (state['ttc'] is not None and state['ttc'] < state['ttc_min']))
        if not justified and state['distance'] / state['ref_gap'] > PEG_RATIO:
            return 'pegged-residual', (
                f"command at limit {state['hold_s']:.1f}s while "
                f"distance/ref_gap={state['distance']/state['ref_gap']:.2f} and "
                f"ttc={state['ttc']} — the error sign or channel is wrong")

    # Branch C: the loop's own output band cannot span the error it must null.
    # One subtraction, no hold-time, because the command sits at its band
    # rather than at the actuator limit and may enter and leave it freely.
    if standing_error is not None:
        reach = authority_reach(loop.band, direction)
        if abs(standing_error) - reach > AUTHORITY_TOL:
            return 'authority-limited', (
                f"standing error {abs(standing_error):.2f} exceeds this loop's "
                f"band reach {reach:.2f} (band {loop.band}) — no gain inside "
                f"the band can null it; the cascade topology is wrong")

    if frozen:
        return 'frozen-integrator', (
            f"integral moved {int_movement:.3e} while error held at "
            f"{residuals[-1]:.3f} — not a gain problem")

    if any(abs(gain_variants[k] - gain_variants[0]) > GAIN_TOL for k in gain_variants):
        return 'tuning', 'residual responds to gain changes'
    return 'inconclusive', 'widen the sweep before concluding'
```

Branch C sits after the peg test because a genuinely pegged loop is the cheaper
finding to act on, and before the frozen test because a bounded-authority loop
can integrate perfectly well — the integral moves, the command moves, and the
error simply never reaches zero.

## Corrective action per verdict

- **`reset-in-loop`** → delete the `reset()` call inside the stepping loop.
  Keep it only where a genuinely new episode begins. Re-run; the reset count
  must read zero for the segment.
- **`pegged-residual`** → do not touch the band and do not sweep gains. The
  outer loop is commanding full authority against a setpoint it should already
  have satisfied, which means the error it reads has the wrong sign or comes
  from the wrong channel. Return to the channel classification. A
  "bumpless-transfer" term added here smooths the discontinuity and hides the
  wrong sign; it does not correct it.
- **`authority-limited`** → change the cascade, not the clamp. Either route the
  gap loop's output through an acceleration-level stage (its reach is the
  actuator's, not a speed band's), or feed the lead rate directly while the gap
  is short, or add a lead-rate feedforward term. **Widening the band to admit
  the offset is the vacuous fix**: the assertion goes green, the actuator demand
  grows, and the design is unchanged — the same failure as widening an
  emergency threshold to admit observed braking
  (`vehicle-dynamics/references/acceleration-limits.md`). Cross-link
  `simulation-metrics/references/mechanism-assertions.md`'s `assert_authority`,
  which is the pre-sweep form of this same test.
- **`frozen-integrator`** → unbind the integrator from the actuator band: give
  the outer loop its own band, or gate it on the downstream loop's saturation
  state. Then re-run.
- **`tuning`** → resume a bounded gain search against the written pass
  criterion.
- **`inconclusive`** → widen the sweep once before concluding.

In all four structural cases, do not run another gain sweep first: a loop with
no working integral behaves proportionally, so every sweep plateaus at the same
offset, and a loop whose band cannot reach the target plateaus regardless of its
integral.

## Verification

```python
diag, why = diagnose_residual(loop, history, gain_variants, state,
                              standing_error, direction)

if diag == 'reset-in-loop':
    assert loop.resets == 0, (
        f"reset() still called {loop.resets}x inside the loop — delete it")
elif diag == 'frozen-integrator':
    assert abs(history[-1]['integral']) > INT_TOL, (
        "integrator still frozen — check the gating test reads this loop's band")
elif diag == 'pegged-residual':
    ratio = state['distance'] / state['ref_gap']
    assert ratio <= PEG_RATIO or state['ttc'] is not None, (
        f"still pegged: command at limit with distance/ref_gap={ratio:.2f} and "
        f"ttc={state['ttc']} — reclassify the channel, do not sweep gains")
elif diag == 'authority-limited':
    reach = authority_reach(loop.band, direction)
    assert abs(standing_error) <= reach, (
        f"standing error {abs(standing_error):.2f} still outside band reach "
        f"{reach:.2f} — change the cascade (acceleration-level output or a "
        f"direct feedforward path); do not widen band {loop.band}")

assert residuals[-1] < prior_residual - TOL or standalone_ok, (
    "residual unchanged — re-examine the band assignment and the reset sites, "
    "not the gains")
if residuals[-1] >= prior_residual - TOL and not standalone_ok:
    raise SystemExit("no improvement after the structural fix; re-read the "
                     "integrator history for a second wipe site")
```

Failing the reset assertion sends you back to the call sites, not to the tuning
section. Failing the peg assertion sends you to
`vehicle-dynamics/references/recorded-input-vs-simulated-state.md`: the
correction is upstream of every gain. Failing the authority assertion means the
band was left in place and the residual never had a chance — implement the
topology change and re-run; if the topology change was made and the standing
error persists, the offset is not what you computed (re-derive it against the
row-joined source) rather than a reason to widen the band. A loop whose
integrator moves but whose error still does not fall is a genuine tuning case
and may then be swept.
