---
name: transaction-trace-analysis
description: Teaches evidence-based analysis of transaction logs and traces. Use when reconstructing transaction behavior from tables, TSV/CSV files, timestamps, counters, object histories, validation records, abort records, retries, partial logs, or when producing classified transaction outputs from trace evidence.
---

# Transaction Trace Analysis

Use this skill when the task provides concrete logs, tables, counters, timestamps, or partial records and asks you to infer transaction behavior.

This skill is about *reconstruction under partial evidence*:

- normalize columns into a stable event vocabulary
- reconstruct per-transaction intent and per-object version timelines
- join them through explicit fields (not through row order guesses)
- produce a minimal, auditable classification for the required output

## Quick Reference (pick the next file to read)

| If you need… | Read |
|---|---|
| Mapping weird columns into tx/key/op/timestamp/counter/status/reason | [trace-schema-normalization.md](references/trace-schema-normalization.md) |
| Grouping events per transaction and avoiding “attempt vs request” mixups | [transaction-history-reconstruction.md](references/transaction-history-reconstruction.md) |
| Reconstructing a per-key version timeline from writes/validation | [object-version-history.md](references/object-version-history.md) |
| Interpreting timestamp/counter semantics and scope correctly | [timestamp-and-ordering-fields.md](references/timestamp-and-ordering-fields.md) |
| Understanding validation failures, abort reasons, and conservative checks | [validation-and-abort-records.md](references/validation-and-abort-records.md) |
| Avoiding overclaims when the trace is incomplete | [evidence-quality-and-uncertainty.md](references/evidence-quality-and-uncertainty.md) |
| Emitting deduped/sorted ids and minimal justifications | [output-classification-patterns.md](references/output-classification-patterns.md) |
| Binding a class predicate to the columns and falsifying it before scaling | [predicate-derivation.md](references/predicate-derivation.md) |
| Pinning "the version T read" to the field that names it | [read-version-identification.md](references/read-version-identification.md) |

## Trace Ledger (what you build first)

Build two tiny ledgers before doing any deep inference:

### Transaction ledger

```text
txn_id -> {
  seen_keys: [...],
  read-evidence: (key, observed_version_fields...),
  write-evidence: (key, installed_version_fields...),
  validation/abort-evidence: [...],
  candidate_commit_fields: ...,
}
```

### Object ledger

```text
key -> timeline [
  { event: write/abort/validate, txn_id, version_fields, counter_fields },
  ...
]
```

Only after both exist should you attempt joins like “did T’s read become stale?” or “could an aborted T have committed?”

## Workflow (operational)

1. **Schema normalization**: name every column; identify scope and, for each, whether it was sampled *before* the transaction's decision point or *at/after* it.
2. **Pin derived quantities to the field that names them**: when a column's meaning *is* the value you need (the version read, the version written), use it directly and never reconstruct it from an event that happened later. Hand-derive one record's full timeline and check the derived value against the naming field before writing any rule.
3. **Per-txn and per-key reconstruction**: summarize each txn's evidence; build a timeline per key and validate what orders it (version field? access counter?). Keep every field the decision cites in the aggregate.
4. **Decision modeling**: re-express the protocol’s decision rule in terms of the dictionary. Every comparison cites the dictionary row that licenses it; every column the rule does not read is marked *unused with a reason*. State the dataset's invariants as sentences, then check each inequality against them — an inequality contradicting an invariant is a sign error, not a tolerance.
5. **Classification**: prove “must abort” vs “could commit” vs “unknown from evidence.” State the entity-level fold explicitly (causal / universal / existential) and justify it; falsify the whole predicate against a rival before scaling it.
6. **Output**: dedupe ids, sort if required, write exact format.

Read references/predicate-derivation.md when the label turns on an inequality over two or more columns and you are about to apply one predicate to every row. Skip when the label is a direct field lookup with no derived comparison.

Read references/read-version-identification.md when the rule needs a quantity the transaction held before its decision point (the version it read, its local timestamp) and the trace also carries state sampled at or after abort. Skip when every field the rule reads is recorded by the transaction itself at its own decision point.

## Common Pitfalls

- **Treating per-key counters as global order.**
- **Using file row order as time order without justification.**
- **Calling something ‘unnecessary’ without exhibiting a safe order consistent with evidence.**
- **Writing the predicate from the task prose rather than the column dictionary**: the field the validator compares is often not the field the prompt names, and an unread column is an incomplete rule, not noise.
- **Inverting a post-decision column to recover a pre-decision fact**: state sampled at abort or later reflects a world the conflict already changed, so it cannot witness what the transaction held; use the naming field, or label unknown.
- **Verification that cannot fail**: auditing only items where your candidate rules agree, reading back only format invariants and cardinality, or asserting away a residual bucket of unclassified records — each says nothing about membership.
