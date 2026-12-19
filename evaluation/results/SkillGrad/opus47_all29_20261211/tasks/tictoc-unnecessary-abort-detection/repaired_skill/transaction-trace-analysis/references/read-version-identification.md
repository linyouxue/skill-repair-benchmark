# Read Version Identification

Use this chapter when a predicate needs the version a transaction *read*, and the trace
offers both a field that names it and fields that record state at a later event. The failure
it prevents: reconstructing "what T read" by inverting a field sampled at or after the
conflict, then binding every branch of the predicate to that reconstruction.

## 1. Classify every field by when it was sampled

Before writing a branch, label each column `pre-decision` or `post-decision` relative to the
event the label is about:

```text
column | meaning | scope | sampled_at: pre-decision | post-decision | unobserved
```

A `post-decision` column records state *at or after* the outcome was already determined. It
answers "what was true when the record was written", not "what the transaction held". A
`pre-decision` column records what the transaction itself knew at its decision point.

```python
PRE = {"local_wts", "ats_at_write"}      # held by the reader; names the version seen
POST = {"current_wts", "ats_at_abort"}   # sampled when the conflict was already recorded
# Runtime branch: no branch may invert a post-decision column into a pre-decision fact
for branch_field in predicate_fields:
    if branch_field in POST and PRE_WANTED_BY_BRANCH:
        raise SystemExit(
            f"{branch_field} was sampled at or after the decision point; "
            "it cannot witness a pre-decision value. Use the field that names it.")
```

## 2. Prefer the field that names the value; never reconstruct it

When the trace contains a column whose meaning *is* the read version, that column is the
anchor. A reconstruction is only legitimate when no such column exists.

Choose one of three branches, in this order:

**Branch A — field-named (preferred).** Use the naming column directly. Validate once: the
named version must appear in the per-key version timeline at a position consistent with the
reader's other pre-decision fields.

**Branch B — counter-reconstructed (degeneracy check mandatory).** If the read version must
be recovered from an access counter, first verify the counter is `pre-decision`; a counter
sampled at abort has already been ticked past the read, so "last write with
`ats_at_write < ats_at_abort`" frequently returns the conflicting write itself. Then run the
degeneracy check:

```python
reconstructed = reconstruct_read(row, writes_on_key)
# Degenerate iff the "read" is almost always the very write that conflicted with it
degenerate = reconstructed == next_write_after(row, reconstructed)
if degenerate_share(rows) > DEGENERACY_TOLERANCE:      # small fraction, not a majority
    raise SystemExit(
        "reconstruction returns the conflicting write on most rows — "
        "it is inverted, not tuned. Use the naming column or label unknown.")
```

A branch whose two sides collapse to the same record on most rows fires vacuously. That is
not a threshold to adjust; it is proof the reconstruction is wrong.

**Branch C — unobserved.** If neither a naming column nor a pre-decision counter exists, the
read version is unobserved. Do not force `necessary`/`unnecessary`: label `unknown` and say
which fact is missing. When the task text states that an event is *not recorded*, any branch
that depends on it is answering a different question than the one asked — delete the branch.

## 3. Reconcile the anchor against the predicate's other inequalities

A correct anchor still produces a wrong rule if a gate is written in the opposite direction.
State the dataset-wide invariants as sentences, then test every inequality against them:

```python
# Runtime branch: an inequality that contradicts a stated invariant is a sign error
assert all(r.local_wts < r.current_wts for r in rows), "invariant does not hold — re-derive"
# The gate below selects exactly the rows whose read was ALREADY invalidated — inverted
suspect_gate = [r for r in rows if r.commit_ts <= r.local_wts]
if len(suspect_gate) == len(rows):
    raise SystemExit("gate selects every row — it inverts the invariant, fix the direction")
```

Also express the same policy two equivalent ways and require agreement on the full dataset;
disagreement localises the misbound dictionary row faster than any single formula inspection.

## 4. Hand-derive one record before any sweep

Pick one record where the reconstruction and the naming column have a chance to differ.
Write out, in full field values, the timeline: the named read version, every write installed
on that key with its version field, and the decision point. Then check:

- does the reconstructed value equal the named value?
- is the conflicting writer's version inside the interval the rule treats as safe?

If the reconstruction disagrees with the naming column even once, the reconstruction is wrong.
The data is not "hard to decide" — the rule is. Records the rule cannot explain are a
falsifier; size them and read them one by one before the next sweep.

## Verification

After the predicate runs, confirm the anchor held end to end:

```python
written = load_output(path)
for i in sample(written, 5):
    row = record(i)
    if row.read_version_source != "field-named":
        fail(f"{i} classified from a reconstructed read version — re-derive from the naming column")
if residual_bucket:            # rows no branch claims
    for r in residual_bucket:
        print(full_field_dump(r))
    raise SystemExit("unclaimed residual bucket — it falsifies the predicate, inspect before emitting")
```

On a failure here: return to step 1 for the field the failing id implicates, re-run branch
selection (A before B before C), and regenerate the whole output. Do not widen a tolerance
so the emitted set survives.
