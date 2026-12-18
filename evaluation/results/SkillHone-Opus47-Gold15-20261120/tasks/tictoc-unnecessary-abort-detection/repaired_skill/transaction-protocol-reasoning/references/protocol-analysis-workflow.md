# Protocol Analysis Workflow

Use this workflow when reading a transaction protocol paper, implementation note, or task specification, and you need to understand what it guarantees and where it can fail.

## Deliverable (what you should end up with)

You should be able to produce these artifacts without re-reading the spec:

```text
Protocol ledger (1 page): contract + state + per-operation rules + invariants
Example pack (3–6 cases): boundary-focused executions
Decision rubric: necessary abort vs conservative abort vs unsafe commit vs unknown
```

## Zero-Assumption Rule

Assume the protocol is *given* and potentially underspecified. Do not fill gaps by “common sense defaults” unless the spec explicitly states them. Instead, record gaps as:

- underspecified (multiple interpretations possible)
- conservative by design (proof uses sufficient condition)
- requires extra state not described (implementation detail missing)

## 1. Identify The Contract

Write down the claimed guarantee and scope:

- guarantee: serializability, strict serializability, snapshot isolation, opacity, or a weaker internal property
- scope: committed-only vs includes live/aborted transactions
- goal: fewer aborts, less blocking, lower metadata, better scalability

Concrete questions:

| Question | Why it matters |
|---|---|
| Is real-time order required? | distinguishes “reordered but serializable” from “illegal” |
| Are dirty reads allowed? | changes what live/aborted transactions may observe |
| Are predicates/phantoms in scope? | determines if key-level evidence is sufficient |

Quick output for this step:

```text
contract: [serializable | strict | SI | opacity | ...]
scope: [committed-only | includes live/aborted]
objects: [keys only | keys+predicates | ...]
```

## 2. Name The Entities

Identify and name the protocol’s units:

- transactions
- objects: tuples/records/keys/pages/predicates
- versions
- time: logical timestamps, physical time, epochs
- coordination: locks/latches, validation records
- ordering aids: counters, sequence numbers, access counters

Rule: never keep an entity unnamed. Replace “it” with a symbol (T, x, v, ts).

## 3. Separate Execution From Validation

Many protocols execute speculatively and decide later. Keep distinct:

- what happens during reads and writes
- what metadata is remembered locally
- what is rechecked at validation
- what becomes globally visible at commit

Write this as a table:

| Phase | Reads do… | Writes do… | Local metadata | Global metadata |
|---|---|---|---|---|
| execute | | | | |
| validate | | | | |
| commit | | | | |

Interpretation check:

- If the protocol chooses a timestamp/order at validation, separate “candidate” vs “final” fields.
- If reads can extend metadata, record whether that extension is logically part of execution or validation.

## 4. Extract Rules (turn prose into transitions)

For each operation, write a rule of the form:

```text
precondition -> action -> metadata update -> possible failure/abort
```

Minimum set: `read`, `write`, `validate`, `commit`, `abort`, `retry`, and any timestamp-update rule.

Rule-writing template:

```text
OPERATION:
  inputs:
  reads global state:
  writes global state:
  writes local state:
  success condition:
  failure/abort/block condition(s):
```

## 5. Derive Invariants (what metadata *means*)

Convert rules into properties the metadata must preserve.

Examples:

- a version validity claim means no allowed overwrite invalidated it before time t
- a lock owner excludes conflicting operations
- a read-set entry identifies the exact version observed, not just the key

Practical test: an invariant should be usable as a “because …” clause in one sentence.

## 6. Test Small Histories (boundary-first)

Build two- and three-transaction histories that include one conflict at a time, then add a second conflict to force coupling.

Small-history checklist:

- one object, 2 txns: rw, wr, ww
- two objects, 2–3 txns: cross-key timestamp coupling; write-skew structure
- equality boundaries: \(=\) vs \(<\), \(<=\), \(>\), \(>=\) on timestamps/version ids

How to run a small history:

1. Write the initial global state.
2. Execute operations in the chosen interleaving.
3. After each operation, update the global/local state *exactly as the rules say*.
4. At validation/commit, apply the success/failure predicates.
5. Record: commit/abort/block outcome + which rule decided it.

## 7. Classify Decisions

For each commit or abort the protocol would make, classify:

- required for correctness
- conservative but safe (false abort)
- unsafe because it permits an invalid history
- underspecified / unknown from available evidence

Classification discipline:

- **unsafe commit** requires a concrete contradiction with the contract (e.g., dependency cycle, invalid read visibility).
- **conservative abort** requires a concrete witness that the history is safe (serial order or timestamp assignment).
- **unknown** is acceptable when the protocol doesn’t define enough state/rules to decide.

### Reduction to a trace decision procedure

Once the protocol’s serialization-point rule is explicit, turn the classification into a procedure over
trace fields so it can be applied mechanically and audited. Write it in this shape:

```text
For each failed predicate P on key k with fields (local version L, observed/current version C, chosen ts T):
  history(k) = all writes to k with wts > L, sorted
  witness if: no write on k has L < wts <= T      -> can serialize T before all superseders -> conservative/false abort
  necessary if: some write on k has L < wts <= T  -> T is at/after a superseder it must observe -> truly stale
```

Rules that keep this procedure honest:

- **Use the successor, not the latest.** `C` (the value observed at validation) is usually the *latest*
  write, which can be much later than the write that actually superseded `L`. Locate the *first*
  successor in the per-key history, then compare it to `T`. Both directions of error are possible:
  `C > T` does not imply safe, and `C != L` does not imply unsafe.
- **State equality boundaries explicitly, then derive them.** Which side of an `=` belongs to “safe” vs
  “necessary”? Derive it from the interval shape instead of choosing: a version is current on `[wts, next)`,
  so a superseder *at* the chosen point already ended the read version’s validity. Only flip that if the
  protocol text itself orders an equal-timestamp event after the validating transaction.
- **Decide whether the serialization point is movable.** If the candidate timestamp is derived from what the
  transaction observed (e.g. the maximum read version), the transaction cannot commit earlier, so everything
  at or below that point is in its way. If it is a free counter with slack, an event exactly at the point
  may be orderable after it. Settle this from the trace before comparing.
- **Pick the unit of the answer from the deliverable’s verb *and from the trace shape*.** “Could have been
  left in execution” means the transaction had to be clean on *every* failed predicate of a single attempt,
  so one genuinely unsafe record within that attempt vetoes it. Before choosing veto, group the records by
  transaction id and inspect whether they share one chosen timestamp (one attempt, use veto) or spread
  across several chosen timestamps (several attempts, classify each attempt separately and report the
  transaction iff *at least one* attempt is clean). Say which case the trace is in and which rule you
  used. The wording and the shape have to agree; if they do not, one of them is being misread.
- **Watch for the unit trap.** A transaction’s `commit_ts(T)` is a single candidate for all of its
  reads; a record can only be “safe at T”, not “safe at some other T’” — do not silently substitute
  per-record timestamps.
- **Handle records that do not fit the shape.** A sentinel observed version, an identifier absent from the
  version history, or a `current` value equal to the transaction’s own timestamp are schema cases: decide
  once what each means, keep the authoritative field (the write history) in charge, and never let a
  `get(key, default)` decide silently.
- **Do not let unrecorded fields block the decision.** If a field (e.g. a read-validity timestamp) is not
  in the trace, check whether the protocol’s rules make the answer independent of it before declaring
  “unknown”. If the task statement says a field is not needed, do not reintroduce it as a precondition.
- **Make the procedure cheap.** Sort each key’s history once and bisect per record; a per-record scan of the
  history is quadratic and will dominate the run on realistic traces.
- **Accept only a one-sentence policy.** “`L` is valid at `T` iff no write lies in `(L, T]`; report a
  transaction iff all of its failed records are valid” is auditable. A policy that needs an “it depends”
  still has an unpinned choice — resolve it, then classify.
