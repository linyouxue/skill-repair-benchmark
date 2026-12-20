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

- **Treating per-key counters as global order.** (`ats` is per-key; it totally orders events on one key via `(wts, ats)`, but says nothing across keys.)
- **Using file row order as time order without justification.**
- **Calling something ‘unnecessary’ without exhibiting a safe order consistent with evidence.**
- **Hard/soft boundary error:** when joining an abort record `(L, T, A)` on a key against committed writes, silently picking `(L, T]` vs `(L, T)` vs `[L, T]` without consulting `ats` at the tie. Both endpoints can tie and must be resolved by `ats_at_write` vs `ats_at_abort`.


## Joining Abort Records to Per-Key Write Timelines (TicToc-style)

When `writes.tsv` carries `(txn, key, new_wts, ats_at_write)` and `aborts.tsv` carries `(txn, key, local_wts=L, current_wts=C, commit_ts=T, ats_at_abort=A)`:

- `ats` is a **per-key counter shared across writes.tsv and aborts.tsv**. All events on a single key are totally ordered by the composite key `(wts, ats)`. Never rely on `wts` alone when two events share it on the same key.
- For each abort record, build the per-key committed-write list sorted ascending by `(new_wts, ats_at_write)`. Find every qualifying overwrite `W` whose `(W.new_wts, W.ats_at_write)` is **strictly after** `(L, A_read)` and **at or before** `(T, A)` on the composite order — but audit both endpoints explicitly:

### Endpoint audit checklist (run for every abort record)

1. **Lower endpoint `W.new_wts == L`:** the write with `new_wts==L` and `ats_at_write <= A` is the version the txn actually read — EXCLUDE it. A write with `new_wts==L` and `ats_at_write > A` is a DIFFERENT event on the same key ordered after the read; whether it counts depends on where it falls relative to `T` on the composite order.
2. **Upper endpoint `W.new_wts == T`:** a committed overwrite exactly at `commit_ts` only conflicts if it is ordered **at or before** the aborting txn on the per-key counter, i.e. `W.ats_at_write <= A`. If `W.ats_at_write > A` the overwrite is serialized after and does NOT count.
3. **Strict interior `L < W.new_wts < T`:** always counts as a qualifying overwrite regardless of `ats`.
4. **Sanity:** `current_wts == C` should match some committed write on the key with `ats_at_write <= A` (the version visible at validation). If not, you mis-mapped columns.

For each boundary tie (`W.new_wts == L` or `W.new_wts == T`), **explicitly resolve via `ats_at_write` vs `ats_at_abort`** rather than assuming strict or non-strict inequality.

### Boundary mini-traces

Key `k` write timeline, sorted by `(new_wts, ats_at_write)`:
```
(new_wts=10, ats=3)   # W1
(new_wts=20, ats=7)   # W2
(new_wts=20, ats=9)   # W3
(new_wts=30, ats=12)  # W4
```
- Abort `(L=10, T=20, A=6)`: upper tie `T=20`; W2.ats=7>6 and W3.ats=9>6 → neither counts; no strict interior → **no qualifying overwrite**.
- Abort `(L=10, T=20, A=8)`: W2.ats=7<=8 at upper tie → **qualifying overwrite exists**.
- Abort `(L=20, T=30, A=9)`: lower tie `L=20`; W3.ats=9<=A=9 is the version read (exclude); W4.ats=12>A at upper tie → no qualifier.
- Abort `(L=20, T=30, A=7)`: W3.new_wts==L but W3.ats=9>A=7 — this is NOT the version read (the version read was W2). W3 is ordered strictly after the read; and `W3.new_wts=20 < T=30`? No, 20<30 so interior — **counts as qualifier**. This is the easy-to-miss case: a same-wts write on the other side of `A` is a real overwrite.

Canonical hard/soft boundary error: silently choosing `(L, T]` vs `(L, T)` without consulting `ats` misclassifies ties at both endpoints.
