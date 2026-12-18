# Object Version History

Group trace records by object or key to reconstruct the sequence of versions and validation evidence.

## Per-Object Timeline

For each object, collect:

- committed writes
- write timestamps or version identifiers
- access counters or sequence numbers
- reads if logged
- validation failures involving that object
- metadata changes such as read timestamp extensions

Sort only by fields that truly order the object history.

## Version Intervals

When timestamps define version validity, derive intervals:

```text
version created at write timestamp w
version superseded by next write timestamp n
candidate valid logical interval: [w, n)
```

Some protocols also record read timestamps or extension metadata that can extend a version's known validity.

## Cross-Checking Writes

For each write record, check:

- whether the transaction id appears elsewhere
- whether the write timestamp matches the transaction's commit timestamp
- whether per-object counters increase as expected
- whether multiple writes share the same timestamp because they belong to one transaction

## Successor Lookup (the interval that matters)

When a read observed version `L` and the transaction later chooses a serialization timestamp `T`, the
relevant question is *which writes fall strictly between them*, not which write is latest:

```text
writes_after_L = [w for w in per_key_writes if w > L]   # sorted ascending
first_successor = writes_after_L[0] if writes_after_L else None
stale_at_T = first_successor is not None and first_successor <= T
```

A trace’s “current version” field (`C`) is a snapshot of the *latest* write at validation time; it can
differ from the first successor whenever the key was written more than once after `L`. Derive the
successor from the per-key write history rather than substituting `C`, and note that neither
`C > T` nor `C != L` alone settles the classification.

## Object-Centric Questions

Ask:

- what version existed when a transaction read?
- what newer versions existed by validation time?
- is there evidence that the old version was still valid for the candidate serialization point?
- does the trace prove invalidity, prove safety, or merely show that the protocol lacked proof?
