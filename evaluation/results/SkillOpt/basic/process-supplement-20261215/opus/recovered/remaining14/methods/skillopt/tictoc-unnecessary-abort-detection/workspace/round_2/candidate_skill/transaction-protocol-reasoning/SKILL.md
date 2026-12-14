---
name: transaction-protocol-reasoning
description: Teaches how to reason from a transaction protocol’s rules to a working model. Use when analyzing a concurrency-control paper, spec, or algorithm to identify state, metadata, invariants, operation rules, examples, counterexamples, guarantees, false aborts, unsafe commits, or tradeoffs before inspecting concrete traces.
---

# Transaction Protocol Reasoning

Use this skill when **a protocol is already given** (paper, spec, pseudocode, implementation notes) and you need to understand what it guarantees and how its rules imply commit/abort behavior.

This skill does **not** ask you to invent a protocol. It teaches how to read a protocol description as a set of rules, turn those rules into checkable predicates/invariants, and then reason about safety vs conservatism.

## What “done” looks like

By the end you should have:

- a one-page **Protocol Ledger** (state + rules + invariants)
- a minimal **example pack** (3–6 tiny histories) that exercises boundaries
- a clear statement of:
  - the protocol’s **proof object** (what metadata it relies on), and
  - its likely **false-abort** and **unsafe-commit** failure modes

## Quick Reference (pick the next file to read)

| If you need… | Read |
|---|---|
| A step-by-step protocol reading workflow | [protocol-analysis-workflow.md](references/protocol-analysis-workflow.md) |
| Inventory protocol state + what each field proves | [state-and-metadata-modeling.md](references/state-and-metadata-modeling.md) |
| Restate read/write/validate/commit/abort as explicit rules | [operation-rule-analysis.md](references/operation-rule-analysis.md) |
| Extract invariants from rules (and distinguish conservative ones) | [invariant-extraction.md](references/invariant-extraction.md) |
| Build a small history suite that hits boundary behavior | [example-construction.md](references/example-construction.md) |
| Build minimal counterexamples (unsafe commit vs conservative abort) | [counterexample-construction.md](references/counterexample-construction.md) |
| Compare two protocols by guarantees + metadata + allowed histories | [protocol-comparison.md](references/protocol-comparison.md) |

## Protocol Ledger (the “shape ledger” equivalent)

Before you chase details, build a one-page protocol ledger:

```text
Claimed guarantee:

Global state:
  - per-object metadata: ...
  - global clock/counters: ...

Per-transaction state:
  - read set entries: (key, version-id?, local ts fields?, ...)
  - write set entries: (key, buffered value?, lock?, ...)
  - timestamps: start_ts?, commit_ts?, bounds?

Operations (as rules/predicates):
  read(key): preconditions, version selection, metadata recorded/updated, failure modes
  write(key): ...
  validate(txn): ...
  commit(txn): ...
  abort/retry(txn): ...

Proof object:
  - what metadata/rules constitute the correctness argument?
  - what does the protocol “check” to justify commits?
```

If you cannot fill a ledger line item without hand-waving (“it probably…”), you have found an underspecified part of the protocol. That is often where conservative aborts come from.

## Workflow (operational)

1. **Extract the contract**: what does “correct” mean and what is in-scope?
2. **Inventory state**: list each field, its scope, and what history fact it is intended to prove.
3. **Restate rules**: convert prose/pseudocode into explicit “if … then … else abort/block” rules.
4. **Derive invariants**: state what must always be true if the rules are correct.
5. **Run the example pack**: step through 3–6 tiny histories and apply the rules mechanically.
6. **Locate conservative vs unsafe edges**:
   - conservative: rules reject a safe history (false abort / blocking)
   - unsafe: rules accept a history that violates the contract

## Common Failure Modes To Look For

- **Metadata insufficiency**: protocol needs old-version validity but stores only latest.
- **Scope mismatch**: uses per-key evidence to enforce cross-key ordering claims.
- **Over-approx validation**: uses a sufficient condition (safe) that is not necessary (causes false aborts).


## Worked Derivation: TicToc Unnecessary-Abort Predicate

Do not guess the interval endpoints. Derive them from TicToc's two rules, then resolve boundary cases using the per-key access counter (`ats`) and the serialization interval.

### Rule A — commit_ts selection
For a validating transaction, `commit_ts = T` is the **smallest** value consistent with:
- every write `w ∈ WS`: `T ≥ w.new_wts` (writes install at T),
- every read `r ∈ RS` of version with `(wts=L, rts=R)`: `T ≥ L` (can't commit before the version existed), and the version's rts must extend to cover T.

T is fixed before each read is judged.

### Rule B — rts extension / read validity
A read of version `L` is valid at commit_ts `T` iff that version is still the "live" version over the serialization interval ending at T — i.e., **no committed overwrite of that version is serialized strictly before T** on the serialization order.

The serialization order on a single key is NOT just `new_wts`: when two events on the same key share a timestamp, the per-key access counter `ats` breaks the tie. `ats_at_write` and `ats_at_abort` draw from the same counter.

### Endpoint analysis (do not pick a fixed inequality)

Let `W` be some committed write on the same key with `W.new_wts` relative to `L` and `T`:

| W.new_wts range          | Classification contribution                                                                                             |
|--------------------------|-------------------------------------------------------------------------------------------------------------------------|
| `W.new_wts < L`          | Older than the read version → not an overwrite of it. Ignore.                                                            |
| `W.new_wts == L`         | SAME version as the one read (same wts). Exclude: it is not an overwrite of itself. (Verify via `ats`: `W.ats_at_write` identifies this exact version.) |
| `L < W.new_wts < T`      | Strict interior overwrite, serialized before T on any valid order → **NECESSARY abort** contribution.                    |
| `W.new_wts == T`         | BOUNDARY. Resolve via `ats`: if `W.ats_at_write ≤ ats_at_abort`, W is serialized at/before the aborter on the per-key order → **NECESSARY**. If `W.ats_at_write > ats_at_abort`, W is serialized after → ignore. |
| `W.new_wts > T`          | Serialized after T → the aborter could commit at T before W. Ignore.                                                     |

**Per-record predicate.** An abort record is UNNECESSARY iff no committed write on that key falls into either the strict-interior row or the boundary row with the "at/before" ats condition. Otherwise it is NECESSARY.

### Transaction-level rule (explicit)
A transaction is **unnecessarily aborted** iff **ALL** of its abort records are individually unnecessary. A single necessary abort record is enough to make the transaction-level abort justified.

### Why endpoints matter
- Treating `new_wts == L` as an overwrite is the classic false positive: it is the very version the txn read.
- Treating `new_wts == T` as always-necessary (closed interval `(L, T]`) over-aborts when the tying write actually serialized AFTER the aborter on `ats`.
- Treating `new_wts == T` as never-necessary (open interval `(L, T)`) under-aborts when the tying write was already visible (`ats_at_write ≤ ats_at_abort`).

The reward signal "small hard/soft abort boundary error" is exactly this endpoint at `T`: resolve it with `ats`, not with a hard-coded inequality.
