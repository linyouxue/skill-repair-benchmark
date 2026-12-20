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


## Worked Example: TicToc Unnecessary-Abort Predicate

TicToc is the canonical case of "conservative validation produces false aborts." Pin down the exact predicate from its two rules:

**Rule A — commit_ts selection.** For a validating transaction, `commit_ts = T` is chosen as
`T = max( max over writes w in WS of (w.wts + 1 or similar lower bound), max over reads r in RS of (r.local_rts + 1 if extension needed) )`.
The key fact: T is the smallest value consistent with all reads' current rts and all writes' current wts. T is already fixed before we judge each read.

**Rule B — read validity via rts extension.** A read of version with `wts = L` and `rts = R` is valid at `commit_ts = T` iff the version's rts can be extended to cover T, which requires: **no committed overwrite** `w` on the same key with `L < w.new_wts ≤ T`.
- `w.new_wts == L` is the SAME version the txn read (not an overwrite) — exclude via strict `L < w.new_wts`.
- `w.new_wts == T` IS a conflict: that overwrite is serialized at exactly commit_ts, so the old version cannot have `rts ≥ T` — include via `≤ T`.
- Hence the interval is **half-open on L, closed on T**: `(L, T]`.

**Unnecessary-abort predicate (per abort record).** Given `(txn, key, local_wts=L, commit_ts=T)`:
- **Necessary** iff ∃ committed write on `key` with `L < new_wts ≤ T`.
- **Unnecessary** iff NO such overwrite exists (the read could be extended; TicToc aborted only because single-version storage lost the old version's rts).

**Counterexample 1 (unnecessary; new_wts == L).** Write record `(key=k, new_wts=100)`. Abort record `(key=k, local_wts=100, commit_ts=150)`. The only committed write at `new_wts=100` is the version the txn read; there is no overwrite in `(100, 150]`. Abort is UNNECESSARY.

**Counterexample 2 (necessary; new_wts == T).** Write records `(k, new_wts=100)` and `(k, new_wts=150)`. Abort record `(k, local_wts=100, commit_ts=150)`. Overwrite `new_wts=150` lies in `(100, 150]`. Abort is NECESSARY (serializing the aborter at 150 would conflict with the overwrite at 150).

**Tie-breaking.** When timestamps collide, the per-key access counter `ats` orders operations; `ats_at_write` and `ats_at_abort` share the same counter and disambiguate who "sees" whom. Timestamps alone are not a total order — use ats when `new_wts == commit_ts` or `new_wts == local_wts` to confirm which version was read.

**Transaction-level aggregation.** A transaction `txn` is "unnecessarily aborted" iff **ALL** its abort records satisfy the unnecessary predicate. If any single abort record is necessary, the transaction had at least one read that truly could not be serialized at its chosen `commit_ts`, so the transaction-level abort was justified.

Common off-by-one errors to avoid:
- Using `[L, T]` (wrongly counts the read version itself as an overwrite).
- Using `(L, T)` (wrongly ignores an overwrite serialized exactly at commit_ts).
- Using `local_rts` or `current_wts` instead of `commit_ts` as the upper bound.
