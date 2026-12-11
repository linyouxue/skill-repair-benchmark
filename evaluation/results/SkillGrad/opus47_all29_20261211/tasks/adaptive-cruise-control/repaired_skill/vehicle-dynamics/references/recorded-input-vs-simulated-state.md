# Recorded vs Integrated Channels

Trigger: the deliverable contains a channel that also appears as a column in
the input data, or a coupling argument would move a column the task contract
names as recorded.

## Why the branch exists

Two questions get confused here, and answering the wrong one first inverts the
whole loop. The first is *provenance*: does a column with this name exist in the
input file? The second is *coupling*: can the command this deliverable issues
change this channel's future values? Neither is the deciding question. The
deciding question is what the **task contract** says the channel is: a recorded
measurement the model must track, or a quantity the model must generate.

Both inversions have been observed on the same column name across two tasks:

- **A produced channel read from the recording.** The contract says the gap is
  produced by the loop and only the lead speed is recorded. The code copies the
  gap column every row, so the ego's commands have no causal effect on the
  channel and the controller is regulated against someone else's trajectory. The
  source join passes with zero error, because a copy matches by construction.
- **A recorded channel integrated as state.** The contract says the gap is
  recorded and only the ego speed is integrated. The code seeds the gap once and
  then advances it by `(lead_speed − ego_speed)·dt`. Because the recorded lead
  series came from a different drive, the integration diverges within seconds
  and every downstream error becomes fictional. The loop looks correct in
  miniature and is unphysical in the large.

The coupling heuristic fires in both directions, and in the second case it
argues on the wrong side: "the gap update contains the control signal, so the
gap is state." That argument is valid only when the input column is a
control-independent trajectory. A recorded channel that the controller is
judged against — a sensor measurement the ego's own command is supposed to
track — is not that.

## Decision order — contract first, coupling second, log the disagreement

```python
def classify_channels(output_columns, input_columns, contract, actuator_path,
                      derived_names=()):
    """MEASURED / INTEGRATED / DERIVED, decided in this order.

    (1) the contract sentence naming recorded inputs settles the class;
    (2) the coupling test applies only where the contract is silent;
    (3) a disagreement is logged; it never flips a contract-named class.
    """
    classes, conflicts = {}, []
    for col in output_columns:
        if col in derived_names:
            classes[col] = 'DERIVED'                       # step 0: pure function
            continue
        named = contract.class_of(col)                     # 'recorded' | 'produced' | None
        if named == 'recorded':
            classes[col] = 'MEASURED'
            if actuator_path(col):
                conflicts.append((col, 'contract=recorded, coupling=state'))
        elif named == 'produced':
            classes[col] = 'INTEGRATED'
            if not actuator_path(col):
                conflicts.append((col, 'contract=produced, coupling=input'))
        elif col not in input_columns:
            classes[col] = 'INTEGRATED'                    # nothing to read
        elif actuator_path(col):
            classes[col] = 'INTEGRATED'                    # silent + coupled
        else:
            classes[col] = 'MEASURED'                      # silent + uncoupled
    for col, why in conflicts:
        print(f"CLASS-CONFLICT {col}: {why} — contract governs")
    return classes
```

Two rules this encodes, both of which have been violated in practice:

1. **A contract-named class is not up for review by a heuristic.** If the
   contract says `distance` is a measured input, a chain through
   `ego_speed ← accel·dt` is not evidence that it is state. Same column name,
   opposite class, across two tasks — the contract, not the physics, decides.
2. **A disagreement is a log line, not a licence.** Print it. If the contract is
   genuinely ambiguous, the ambiguity is what to resolve, not the class to
   silently flip.

Record the class plus the one-line reason into the source file as a comment
("`distance`: MEASURED — contract names it as a recorded input; the loop tracks
it"). The reason is what the next edit needs; the label alone does not survive.

## Wiring the loop

```python
for row in sensor_rows:
    if classes['distance'] == 'MEASURED':
        gap = row['distance']                    # tracked, never advanced
    else:
        if gap is None:
            gap = row['distance']                # seed once from first observation
        else:
            gap += (row['lead_speed'] - ego_speed) * dt

    accel = controller.compute(gap, ego_speed, dt)
    accel = clamp_acceleration(accel, max_accel, max_decel, prev_accel, dt)
    prev_accel = accel
    ego_speed = max(0.0, ego_speed + accel * dt)  # the one integrated state
    results.append({..., 'distance': gap, 'speed': ego_speed})
```

Seeding is not reading: seed once so the state starts where the data starts,
then own it — but only for a channel the contract says you own. An update line
for a MEASURED channel must never appear in this loop.

## Runtime verification — three checks, and the third is the one that sees the failure

```python
TOL, RESP_TOL, DIVERGENCE_MAX, DIVERGENCE_WINDOW = 1e-6, 1e-3, 0.5, 5.0

# (1) Source join — MEASURED channels, EVERY row the source populates.
#     No mode guard: the rows where a measured channel was integrated by
#     mistake are exactly the active (non-cruise) rows.
for r in results:
    src = src_at(r['time'], 'distance')
    if src is None:
        continue                             # source absent -> not this check's row
    assert abs(r['distance'] - src) < TOL, (
        f"MEASURED channel drifted at t={r['time']}: out={r['distance']:.3f} "
        f"src={src:.3f} — it was integrated")

# (2) Responsiveness — INTEGRATED channels move under a command perturbation.
base = [r['distance'] for r in simulate(accel_bias=0.0)]
probe = [r['distance'] for r in simulate(accel_bias=DELTA)]
assert max(abs(b - p) for b, p in zip(base, probe)) > RESP_TOL, (
    "state channel did not move under a command perturbation — it is a copy")

# (3) Divergence rate — a STATE channel that ALSO has an input column.
#     Responsiveness cannot distinguish a sound integration from an unphysical
#     one; the ratio against the same-named recording can.
first_active = next(r['time'] for r in results if src_at(r['time'], 'distance'))
for r in results:
    if r['time'] > first_active + DIVERGENCE_WINDOW:
        break
    src = src_at(r['time'], 'distance')
    if src:
        ratio = abs(r['distance'] - src) / abs(src)
        assert ratio < DIVERGENCE_MAX, (
            f"INTEGRATED channel diverged {ratio:.0%} from its recording at "
            f"t={r['time']}: out={r['distance']:.3f} src={src:.3f} — the "
            f"coupling assumption is refuted, reclassify")
```

Read the coverage. Check (1) answers "is a measured channel being advanced?",
check (2) answers "is a state channel being copied?", and check (3) answers "is
the integration physically referable to the recording it claims to explain?".
No two of them subsume the third: an unphysical integration is fully responsive
and passes (2), and a copy passes (1). Withdrawing (1) from the active rows
removes the only rows where a wrong class actually shows.

Corrective action on failure, in order:

- (1) fires → find the `+= rate*dt` line for that channel, delete it, read the
  row value instead, re-run all three checks before any tuning.
- (2) fires → the channel is being copied; return to the decision order,
  re-derive the class, re-run.
- (3) fires → a `MEASURED`/`INTEGRATED` decision was inverted. Do not tune, do
  not add a seeding or sign or "bumpless" term: return to the contract sentence,
  flip the class, and re-run. Forty symptom patches inside this loop have been
  observed and none of them moved the divergence.

## Edge cases

- **A recorded channel the command attaches to physically** (a gap the ego can
  close): still MEASURED if the contract records it. The controller's job is to
  drive toward that measurement; the model's job is not to reproduce it.
- **Missing values in a MEASURED channel**: forward-fill the input, or treat the
  row as having no lead; never substitute an integrated estimate, because the
  difference between the two is exactly what the deliverable reports.
- **A channel with no input column and no dependency on the command**: it is
  INTEGRATED but exogenous — integrate it from its own recorded rate and say so
  in the classification comment, since its insensitivity is correct rather than
  a copy.
- **Sample rows supplied as a target**: they check the wiring, they are not a
  source of values for later rows.
- **Two channels the command couples to each other**: both STATE if the contract
  says so; a split between coupled channels makes them inconsistent at every row
  after the first.
