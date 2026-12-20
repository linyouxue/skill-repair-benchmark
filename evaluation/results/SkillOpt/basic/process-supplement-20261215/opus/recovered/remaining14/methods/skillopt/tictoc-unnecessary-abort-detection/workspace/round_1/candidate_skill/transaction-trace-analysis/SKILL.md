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

1. **Schema normalization**: name every column; identify scope for each counter/timestamp.
2. **Per-txn reconstruction**: summarize each txn’s evidence and candidate serialization point fields.
3. **Per-key reconstruction**: build a timeline per key; validate what orders it (wts? counter?).
4. **Decision modeling**: re-express the protocol’s decision rule in terms of trace fields.
5. **Classification**: prove “must abort” vs “could commit” vs “unknown from evidence.”
6. **Output**: dedupe ids, sort if required, write exact format.

## Common Pitfalls

- **Treating per-key counters as global order.**
- **Using file row order as time order without justification.**
- **Calling something ‘unnecessary’ without exhibiting a safe order consistent with evidence.**


## TicToc Unnecessary-Abort Classification Recipe

When the trace is a TicToc log with `writes.tsv (txn, key, new_wts, ats_at_write)` and `aborts.tsv (txn, key, local_wts=L, current_wts=C, commit_ts=T, ats_at_abort=A)`, use this exact recipe. Timestamp ties at the interval boundary are decided by the per-key access counter (`ats`), not by file order.

### Per-key committed-write index

For each key, build a list of committed writes sorted by `(new_wts, ats_at_write)` ascending. `ats` is the authoritative secondary order whenever two events share a timestamp on the same key — writes with `ats_at_write <= A` were already visible to the aborting transaction, writes with `ats_at_write > A` happened after.

### Per-abort-record rule

For an abort row `(txn, key, L, C, T, A)` on key `k`, search committed writes on `k` for any `W` with:

- `L < W.new_wts < T` → **NECESSARY** (an overwrite is strictly ordered inside the candidate serialization window).
- `W.new_wts == T` with `W.ats_at_write <= A` → **NECESSARY** (tie at upper boundary, but the write was already visible → ordered at/before commit_ts).
- `W.new_wts == T` with `W.ats_at_write > A` → does not count (ordered after this txn).
- `W.new_wts == L` with `W.ats_at_write > A` → does not count (same wts as the version read, but later on the counter → it is the next overwrite, treat as `> L`). In practice `C == W.new_wts` for that write.
- Otherwise no qualifying `W` exists → **UNNECESSARY** (txn could serialize at `T` strictly before every later overwrite on `k`).

Sanity check: every aborts row's `current_wts=C` must equal some writes row's `new_wts` on the same key with `ats_at_write <= A` (the current version observed at validation). If this fails, revisit the schema normalization — you probably swapped columns or missed a write.

### Transaction-level aggregation

A transaction is **unnecessarily aborted** iff every abort record it emitted is UNNECESSARY. If any single abort record is NECESSARY, the transaction is necessarily aborted.

### Worked boundary cases (synthetic)

Key `k` committed-write timeline (sorted by `(new_wts, ats_at_write)`):

```
(new_wts=10, ats_at_write=3)   # W1
(new_wts=20, ats_at_write=7)   # W2
(new_wts=20, ats_at_write=9)   # W3
(new_wts=30, ats_at_write=12)  # W4
```

- Abort `(L=10, T=20, A=6)`: candidate upper boundary `T=20` ties W2/W3. `W2.ats=7 > 6` and `W3.ats=9 > 6`, so neither counts; no `W` with `10 < new_wts < 20` either → **UNNECESSARY**.
- Abort `(L=10, T=20, A=8)`: `W2.ats=7 <= 8` and `W2.new_wts==T` → **NECESSARY** (W2 was already visible, so it is ordered at/before commit_ts).
- Abort `(L=20, T=30, A=9)`: lower boundary tie. `W3.new_wts==L==20` with `ats=9 <= A=9` is the version the txn read (not a later overwrite). No write with `20 < new_wts < 30`; `W4.new_wts==30==T` with `ats=12 > 9` doesn't count → **UNNECESSARY**.
- Abort `(L=20, T=30, A=10)`: `W4.new_wts==T` with `ats=12 > 10` still doesn't count; no strict-interior write → **UNNECESSARY**.
- Abort `(L=10, T=30, A=8)`: `W2` and `W3` are strict-interior (`10 < 20 < 30`) → **NECESSARY** regardless of their `ats`.

Pitfall: using `L < new_wts <= T` without the `ats` tiebreak at `new_wts == T` misclassifies boundary ties as necessary when the overwrite actually happened *after* the aborting txn on the per-key counter. That is the hard/soft boundary error.
