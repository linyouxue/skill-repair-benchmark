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
## Mandatory rule: derive the predicate from the protocol, do not invent one
48. Write the validation/abort rule as an explicit boolean predicate **before** touching the trace. For every field the trace exposes, either (a) use it in that predicate, or (b) write one line saying *why* it cannot affect the outcome. Fields that go unexplained are the strongest signal your predicate is wrong — a well-posed classification task does not hand out dead columns.
49. Translate the predicate mechanically into field names at validation time; each comparison must name **which** quantities of the protocol it corresponds to (e.g. “the version the txn read” vs “the version that exists now” vs “the timestamp at which the txn is being ordered”). If a term in the protocol rule has no source field, record that as an unsupported assumption instead of silently dropping it.
50. Enumerate the boundary cases of the predicate and check which side of the boundary the abort should be on: equality, `ts == wts`, `commit_ts` exactly equal to an existing `wts`, an overwrite landing just before vs just after `commit_ts`. Run one trace row through each case by hand.
## Workflow (operational)
1. **Extract the contract**: what does “correct” mean and what is in-scope?
2. **Inventory state**: list each field, its scope, and what history fact it is intended to prove.
3. **Restate rules**: convert prose/pseudocode into explicit “if … then … else abort/block” rules.
4. **Derive invariants**: state what must always be true if the rules are correct.
5. **Run the example pack**: step through 3–6 tiny histories and apply the rules mechanically.
6. **Locate conservative vs unsafe edges**:
   - conservative: rules reject a safe history (false abort / blocking)
   - unsafe: rules accept a history that violates the contract
## Accept/Reject Boundary — How to Tell “False Abort” From “Correct Abort”
Before labeling any concrete abort record, answer a single, concrete question: **was the transaction’s read still valid at the timestamp it was told to use?** Translate this into the recorded fields:
- Let `L` = the write timestamp the transaction observed on the key (`local_wts`), `C` = the key’s write timestamp at validation time (`current_wts`), and `T` = the candidate commit timestamp (the timestamp the transaction would have been serialized at).
- Overwrite check (version stability): the transaction’s read is stable **iff `L == C`**. If `C != L`, the key was overwritten after the read; the transaction must be ordered **after** that overwrite, so it can only commit at a timestamp `T >= C`. It aborts correctly **iff `T < C`** (its chosen timestamp cannot place it after the overwrite). If `T >= C`, the chosen commit timestamp is already past the overwrite and the read-version change imposes **no** conflict — this abort is unnecessary.
- Read-timestamp check (ordering with later readers): if the key’s read timestamp was extended past `T` before the transaction committed, the transaction aborts. But this only invalidates the read when the extension came from a reader that must be serialized **before** this transaction; if `T` already exceeds the observed extension, the abort is unnecessary. When the trace does not expose the extension, say so and treat the ordering claim as evidence-limited rather than asserting it.
- Never decide necessity by scanning *other keys’* write timestamps or *other transactions’* writes. The decision for a read-set entry is made from `L`, `C`, `T` (and the per-key access counter to disambiguate two accesses at the same timestamp on **the same** key). Pulling in `new_wts` values of unrelated writes converts the test into “does any write exist in this numeric interval”, which is not the protocol’s rule.
- If a transaction has several abort records, a single record with `L != C` and `T < C` (or a genuinely extended rts) makes the abort necessary; only transactions whose every record fails those tests are unnecessary.
## Common Failure Modes To Look For
- **Metadata insufficiency**: protocol needs old-version validity but stores only latest.
- **Scope mismatch**: uses per-key evidence to enforce cross-key ordering claims.
- **Over-approx validation**: uses a sufficient condition (safe) that is not necessary (causes false aborts).
