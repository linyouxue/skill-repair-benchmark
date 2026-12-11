# Ramping, Sanctioning and Reading Back a Limit Command

Trigger: a mode can demand the extreme of the actuator, or the commanded
acceleration stays within a step or two of a limit for more than ~1 s.

## Why this chapter exists

Two successive failures lived here. First the limit was assigned as an
instantaneous step on a mode transition, so the ego speed fell 22 → 18 → 14 →
11 m/s over consecutive steps — a sequence no rate-limited actuator produces.
The ramp fixed that, and the failure relocated to the sustained case: the ramp
arrived at the limit and *stayed there*, holding emergency-level deceleration
for ~6.5 s while the gap in front of the car was 60 m and never closing. The ego
dropped 30 → ~5 m/s and the minimum distance finished 50 m beyond the required
floor.

The read-back that was supposed to catch this had no thresholds. A sign check
passed — braking did open the gap, which is the "right" sign — while the
magnitude was absurd and unbounded. A check without a band is not a check.

A third form of the same hazard is adjacent rather than identical: a run whose
error had plateaued responded by adjusting "clamps and emergency-braking
constants" — moving the very bands the checks are stated against. The clamp was
the outer loop's own speed-correction band rather than this chapter's emergency
threshold, which is why the rule below is stated generally.

## Step 1 — Ramp into the limit, and then bound the hold

```python
MAX_JERK = 5.0          # m/s^3, actuator rate limit
EMERGENCY_HOLD_S = 1.0  # longest a limit may be held outside an emergency

def clamp_acceleration(accel, max_accel, max_decel, prev_accel=None, dt=None):
    accel = max(max_decel, min(accel, max_accel))
    if prev_accel is not None and dt:
        step = MAX_JERK * dt
        accel = max(prev_accel - step, min(accel, prev_accel + step))
    return accel

def limit_sanctioned(accel, limits, state, hold_s):
    """A limit command is admissible only while something justifies it."""
    at_decel = accel <= limits['max_decel'] + 1e-9
    at_accel = accel >= limits['max_accel'] - 1e-9
    if not (at_decel or at_accel):
        return True, 0.0
    emergency = (state['distance'] < state['ref_gap']
                 or (state['ttc'] is not None
                     and state['ttc'] < limits['ttc_emergency']))
    hold_s = hold_s + state['dt'] if (at_decel or at_accel) else 0.0
    if not emergency and hold_s > EMERGENCY_HOLD_S:
        return False, hold_s
    return True, hold_s
```

The sanction condition is stated in terms of the quantity the command reacts
to, not in terms of the mode that issued it. `mode == 'emergency'` is not a
justification: the mode is an output of the same code under suspicion, whereas
`distance` versus the reference gap, and `ttc` versus its threshold, are
observable.

## Step 2 — Branch on the sanction check

```python
ok, hold = limit_sanctioned(accel, LIMITS, state, hold)
if not ok:
    raise SystemExit(
        f"HALT t={state['t']:.1f}: {accel:+.2f} m/s^2 held {hold:.1f}s while "
        f"distance={state['distance']:.1f} vs ref_gap={state['ref_gap']:.1f} "
        f"(ratio {state['distance']/state['ref_gap']:.2f}), ttc={state['ttc']} "
        f"-> not a gain problem: return to the channel classification")
```

Three distinguishable readings, three different next moves:

- **Ratio > 1.5 while braking at the limit, ttc `None` or large** → the outer
  error has the wrong sign or reads the wrong channel. Return upstream; do not
  tune, and do not add a bumpless-transfer term.
- **Ratio near 1 and ttc small, hold long** → genuinely an emergency, but the
  controller is not converging on it: route to the saturated-residual branch of
  `pid-controller/references/anti-windup-scope.md`.
- **Ratio oscillating about 1 with the limit held intermittently** → a tuning
  or junction problem; the bounded sweep is legitimate here.

## Step 3 — Print and read the read-back with thresholds

After any mode transition, print the numbers for the surrounding seconds and
compare each against its band. A printed table nobody thresholds is not a check.

```python
BANDS = {'ratio_max_emergency': 1.5, 'ttc_min': 3.0, 'hold_max_s': 1.0}

def read_back(rows, bands=BANDS):
    """Per-step table + explicit verdict; the verdict is what the run acts on."""
    flags = []
    for r in rows:
        ratio = r['distance'] / r['ref_gap']
        if (r['accel'] <= r['max_decel'] + 1e-9 or r['accel'] >= r['max_accel'] - 1e-9):
            bad_ratio = ratio > bands['ratio_max_emergency']
            bad_ttc = (r['ttc'] is None) or (r['ttc'] > bands['ttc_min'])
            print(f"t={r['time']:7.1f} acc={r['accel']:+6.2f} "
                  f"dist={r['distance']:7.2f} ratio={ratio:5.2f} ttc={r['ttc']}")
            if bad_ratio and bad_ttc:
                flags.append(r['time'])
    return flags

flags = read_back(rows)
assert not flags, (
    f"limit commanded at {flags[:3]} while the gap was >1.5x the reference and "
    f"ttc was absent/large — outer error sign/channel is wrong, go upstream")
```

If the assertion fires, the corrective sequence is fixed: (1) re-run the channel
classification checks in `recorded-input-vs-simulated-state.md`; (2) re-run the
source join on the channel the outer loop reads; (3) only if both are clean does
this become a gain question. A "bumpless" transfer term added before step (1)
smooths a wrong sign rather than correcting it — it was added and then removed
again in a run that had exactly this failure.

## Step 4 — No threshold or clamp a check is stated against may be widened

This is one rule, not a list of exceptions. **Every band in this chapter —
`max_decel`/`max_accel`, the emergency ratio, the ttc minimum, the hold limit —
and every clamp that feeds one, including an outer loop's own output band, is
frozen against observed behaviour.** When a check fires, the design changes; the
band does not. A widened emergency threshold that admits the observed braking
and a widened speed-correction clamp that admits the structural offset are the
same move, and both produce a green check over an unchanged design.

```python
BAND_LIMITS = {'max_decel': -8.0, 'ttc_emergency': 3.0, 'ratio_max': 1.5}

def band_change_allowed(name, old, new, evidence_verdict):
    """Only an independent source can move a band — never an assertion failure."""
    if evidence_verdict == 'limit violated assertion':
        return False, f"{name}: a firing check is not evidence for widening it"
    return True, f"{name}: moved on independent evidence, log it in the report"
```

If the only argument for moving a band is that a check keeps firing, the
argument is for changing the design. Log any legitimate band change with the
independent evidence that justified it, in the same record as the achieved
metrics.

## Verification

```python
ok_ramp = all(abs(rows[i]['accel'] - rows[i-1]['accel'])
              <= MAX_JERK * DT + 1e-9 for i in range(1, len(rows)))
assert ok_ramp, "acceleration stepped past the jerk limit — ramp, do not assign"

flags = read_back(rows)
assert not flags, "unsanctioned limit command remains; return to classification"

unauthorised = [n for n, (o, w) in band_diff.items()
                if not band_change_allowed(n, o, w, band_change_reason[n])[0]]
assert not unauthorised, (
    f"bands widened under assertion pressure: {unauthorised} — revert them and "
    f"change the design instead")
print(f"ramp ok; no unsanctioned limit holds; {len(rows)} rows; bands unchanged")
```

If the ramp assertion fires, the assignment site bypasses `clamp_acceleration` —
route the mode's raw command through it and re-run. If the sanction assertion
fires, do not sweep gains and do not lengthen the emergency hold band to silence
it: an emergency threshold widened to admit the observed behaviour makes the
check vacuous. If the band assertion fires, revert the clamp to its prior value,
re-run, and treat the firing check as a design finding — the same rule applies
to an outer loop's speed band, whose narrow reach is diagnosed in
`pid-controller/references/anti-windup-scope.md` as `authority-limited`.
