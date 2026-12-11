# Asserting a Stated Mechanism, and Halting on a Self-Indicting Diagnostic

Trigger: the source file, its docstrings, or the contract prose state a *how* —
"the gap is integrated each step", "the integrator is gated by the actuator
band", "the command decays the error" — or a self-check produces a verdict that
is really about the deliverable's own modelling assumption, or a residual will
not fall while the loop's own output band is narrow.

## The failure this prevents

A design error survives a whole run because the sentence describing the design
is true as intent, is written where the next edit reads it, and is never
executed. The code does the open-loop thing; the docstring says the closed-loop
thing; nothing compares them.

There is a second, sharper form. The assertion can itself encode the error. A
run whose first profiling command computed the correct formula —
`distance_error = distance − (ego_speed*headway + min_distance)` — then wrote a
class whose docstring reversed it and whose body integrated the gap. The
chapter's own prescribed check `assert_integrated(rows, 'gap', ...)` appears to
catch that; it does not. It certifies that the integration *was performed*,
which is precisely the modelling error. On a contract where the channel is
recorded, `assert_integrated` on it is the bug stated as a test.

There is a third form, about reachability rather than about rows. A run computed
in its own diagnostics that a speed-level correction clamped to a band of
`[−3, +6]` could not null a structural offset of about 10 m/s against a 47.5 m
reference gap — a closed-form statement that the controller's achievable set
excludes the target — and then responded by adjusting clamps and emergency
constants. Neither delivered-row assertion can express "this loop's output range
cannot span the error it must null", so nothing halted.

**The rule: derive the assertion from the contract sentence, not from the
mechanism the code was written to implement.**

## Step 1 — Harvest the mechanism sentences, contract first

Read back every docstring/comment you wrote *and* every mechanism sentence in the
task contract. For each, write down the assertion form the contract implies —
not the assertion that would pass.

```python
CLAIM_PATTERNS = ('integrat', 'accumulat', 'each step', 'per step',
                  'gated by', 'saturat', 'derived from', 'reset',
                  'measured', 'recorded', 'input', 'state', 'target',
                  'clamp', 'limit', 'range')

def mechanism_claims(contract, sources):
    claims = [(line, 'contract') for line in contract.sentences()
              if any(p in line.lower() for p in CLAIM_PATTERNS)]
    claims += [(line, 'source') for line in read_source(sources)
               if any(p in line.lower() for p in CLAIM_PATTERNS)]
    return claims

for line, origin in mechanism_claims(contract, sources):
    print(f"[{origin}] {line}")   # each line needs a matching assertion below
```

A contract line is the strongest claim in the run: it is what the deliverable is
graded against. An unasserted claim — from either origin — is the mechanism
error's hiding place. Delete it or assert it in the same edit.

## Step 2 — Pick the assertion form from the contract's word

Three assertion forms, and they are not interchangeable. Choosing the wrong one
produces a green suite over the exact error under investigation.

```python
def assert_measured(rows, source, col, tol=1e-6):
    """"recorded" ⇒ the delivered column EQUALS the source, every populated row."""
    bad = []
    for r in rows:
        src = source.at(r['time'], col)
        if src is None:
            continue                      # source absent: not this check's row
        if abs(r[col] - src) > tol:
            bad.append((r['time'], r[col], src))
    return bad

def assert_integrated(rows, state_key, dt, tol=1e-6):
    """"produced" ⇒ the per-step update holds on the delivered rows."""
    bad = []
    for t in range(1, len(rows)):
        prev, cur = rows[t - 1], rows[t]
        expected = prev[state_key] + (prev['lead_speed'] - prev['speed']) * dt
        if abs(cur[state_key] - expected) > tol:
            bad.append((cur['time'], cur[state_key], expected))
    return bad

def assert_authority(standing_error, band, name, direction=+1):
    """"reaches the target" ⇒ the output band can span the error it must null."""
    low, high = band
    reach = (high - 0.0) if direction > 0 else (0.0 - low)
    if abs(standing_error) > reach:
        return [(name, abs(standing_error), reach, band)]
    return []

FORM_BY_CLASS = {'MEASURED': assert_measured,
                 'INTEGRATED': assert_integrated,
                 'REACHABLE': assert_authority}
```

Decision line, worth memorising: **if the contract calls the channel recorded,
`assert_integrated` on it is the bug, not the test; if the contract calls it
produced, `assert_measured` on it certifies a copy; and if the loop must null a
standing error, neither of them tests whether it can.** Run the assertion that
matches the claim, never the one that matches the code.

`assert_authority` runs **before the first candidate**, because a sweep inside a
band that cannot reach the target explores a space the answer is not in. When it
fires, the exit is architectural, not a wider band: route the outer loop through
an acceleration-level cascade instead of a speed-level one, feed the lead rate
directly while the gap is short, or add a lead-acceleration feedforward term.
Widening the band until the offset fits makes the check green with the design
unchanged — the vacuous-threshold failure described in
`vehicle-dynamics/references/acceleration-limits.md`, relocated from an
emergency threshold to a control clamp.

Corrective action when an assertion fires: (1) find the assignment that produced
the channel; (2) compare it to the contract sentence; (3) if they disagree, the
contract governs — reclassify, rewrite the assignment, re-run; (4) if they agree,
the defect is elsewhere and the assertion was mis-derived. For
`assert_authority`, the corrective action is a topology change, and it comes
before any gain sweep. Never proceed to tuning with a firing channel assertion:
every metric downstream measures a different system than the one described.

## Step 3 — Classify each diagnostic by what its input channel is

Before trusting a self-check's verdict, ask which channel it reads and who owns
that channel.

```python
def diagnostic_scope(check, owned_channels):
    """'design-finding' means the verdict is about our assumption, not the data."""
    if check.inputs & owned_channels:
        return 'design-finding'
    if check.reference == 'model-output':
        return 'design-finding'      # comparing the model to its own target
    return 'reportable'              # independent source, verdict is about data
```

## Step 4 — Branch on the classification

```python
scope = diagnostic_scope(check, owned_channels)
if scope == 'design-finding':
    print(f"HALT: {check.name} verdict={check.verdict!r} is about our own "
          f"assumption ({sorted(check.inputs & owned_channels)}); "
          f"returning to channel classification")
    reclassify_and_rerun()
else:
    report(check.verdict)
```

Reproducing the `design-finding` verdict after reclassification means the
assumption was sound and the model is wrong elsewhere — go to the divergence
branch, not to the reporting path. A diagnostic that computes an inequality the
design fails — an offset larger than the band, a peak demand above the
actuator's limit, an attained minimum below a data-imposed floor — is a
`design-finding` even when it reads only model quantities, because its subject
is the design.

## Verification

```python
source = read_source(sources)
unasserted = [c for c in mechanism_claims(contract, sources)
              if not has_assertion(c, source)]
assert not unasserted, f"mechanism sentences with no assertion: {unasserted}"

mismatched = [c for c, cls in channel_classes.items()
              if assertion_form_for(c, source) != FORM_BY_CLASS[cls]]
assert not mismatched, (
    f"assertion form disagrees with the contract class for {mismatched}: "
    f"a MEASURED channel asserted with the integration identity (or its "
    f"reverse) certifies the error under investigation")

auth = assert_authority(standing_error, outer_band, 'outer-loop')
assert not auth, (
    f"{auth[0][0]}: standing error {auth[0][1]:.2f} exceeds the band's reach "
    f"{auth[0][2]:.2f} (band {auth[0][3]}) — a topology finding, not a gain "
    f"finding: change the cascade before the first candidate, and do NOT widen "
    f"the band to fit")

assert not any(diagnostic_scope(c, owned) == 'design-finding' for c in checks), (
    "a check reading a command-owned channel is still being reported as data")
print(f"{len(mechanism_claims(contract, sources))} claims asserted; "
      f"{len(checks)} diagnostics classified")
```

If the first assertion fires, write the missing assertion before any further
write to the deliverable. If the second fires, swap the assertion form to the
contract's class and re-run — a green result from the wrong form is worse than a
red one from the right form. If the authority assertion fires, halt the sweep
entirely: pick one architectural exit, implement it, re-run, and only then
consider a bounded search. If the fourth fires, return to Step 4 and halt; do not
write the report with that verdict in it.
