# State And Metadata Modeling

A protocol's behavior follows from the state it maintains. Model both global state and transaction-local state.

## Deliverable (a state inventory you can check off)

Create a checklist-style inventory. Each line should say **scope**, **field**, and **what it is supposed to prove**:

```text
(global/per-key) wts: identifies version creation time (orders versions for key)
(global/per-key) rts: proves version valid through time t (read-extension evidence)
(txn-local/readset) local_wts: which version I read
(txn-local) commit_ts: chosen serialization point candidate
...
```

Also record how the field is updated:

```text
field: updated by [read | write | validate | commit] rule; monotonic? yes/no; scope: per-key/per-txn/global
```

Two fields may share a scope and both be monotone while ordering *different things* — a write timestamp orders versions, an access counter orders accesses. Record the "what it is supposed to prove" column for exactly this reason; if two entries read alike there, you have not yet distinguished them.

## Global State

Look for:

- object values and committed versions
- write timestamps, read timestamps, begin timestamps, commit timestamps, epochs, or logical clocks
- locks, latch state, owners, wait queues, or lock modes
- per-object counters, version identifiers, access counters, or sequence numbers
- dependency summaries such as readers, writers, in-conflict sets, or out-conflict sets

Global state is what other transactions can observe or update.

Common global-state questions:

| Question | What to record |
|---|---|
| Is the system single-version or multi-version? | “latest only” vs “version chain”, and visibility rule |
| Can reads update shared state? | e.g., read timestamps, reader lists, dependency edges |
| What orders events *per key*? | write timestamps, version ids, per-key counters |
| What orders events *globally*? | global commit clock, epochs, monotonic counters |

Protocol-family discriminator (state-only):

- **locks**: lock table, owners, modes → blocking-based protocols
- **single-version timestamps**: per-key RTS/WTS → timestamp ordering style
- **version chains**: multiple versions with commit times → MVCC/SI style
- **dependency edges/summaries**: rw edges, in/out conflict sets → SSI/graph-based

## Transaction-Local State

Look for:

- read set and the exact version or timestamp observed for each read
- write set and buffered values
- chosen or candidate serialization timestamp
- validation status and failure reasons
- retry metadata

Local state is often the only evidence available when a transaction validates.

## Derived State

Some important facts are not stored directly. They may be derived from metadata:

- valid interval for a version
- lower or upper bound on a transaction's serialization timestamp
- dependency edges implied by reads and overwrites
- whether a stale read can be ordered before a newer write

## Modeling Rule

Treat each metadata field as a claim about history. If a field cannot distinguish two histories, then the protocol must handle both histories the same way unless it consults additional evidence.

## Practical Technique: “two histories, same metadata”

To locate conservative abort sources, try to construct:

- History A: transaction T is safe to commit.
- History B: transaction T is unsafe.
- But the protocol stores the **same** metadata for both histories at validation time.

If you can do that, the protocol must either:

- abort conservatively, or
- risk unsafe commits, or
- store additional metadata (e.g., old versions, validity intervals, dependency edges).

Turn this around when you are *reading* a trace rather than a protocol: it becomes a test of your rule, not of the protocol.

```python
def distinguishes(rule, history_a, history_b):
    """A rule that maps two distinguishable histories to the same label is not encoding the protocol."""
    return rule(history_a) != rule(history_b)

# History A: reader observed the old version, overwrite genuinely followed the read
# History B: identical version timestamps, but the overwrite was already installed
#            when the reader read the key (visible only in the access counter)
if not distinguishes(my_rule, history_a, history_b):
    raise SystemExit("rule cannot separate A from B — it does not encode the protocol")
```

If your rule cannot separate history A from history B, it is not the protocol's rule — find the metadata the protocol consults to tell them apart and rebuild the rule around that field. A comparison that merely correlates with the discriminating field over most rows fails exactly where it matters.

## Underspecification checklist

When a paper/spec names a field but not its update rule, explicitly ask:

- is it monotonic?
- is it updated on read, write, validate, or commit?
- is the update conditional (e.g., “if unchanged, extend”)?
- what is the atomicity requirement (per key? global?)?

These are common sources of “the protocol works in the paper but is ambiguous for trace reasoning.”
