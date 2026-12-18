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
1. **Schema normalization**: name every column and state in one line what protocol quantity it stores. Every column must get a job; if a column is never used in the classification, explain why it cannot matter before moving on.
2. **Per-txn reconstruction**: summarize each txn’s evidence and candidate serialization point fields.
3. **Per-key reconstruction**: build a timeline per key; validate what orders it (wts? counter?).
4. **Decision modeling**: re-express the protocol’s decision rule in terms of trace fields — the predicate operates **row-locally** on the abort record’s own columns plus the per-key history, not on a window scan over unrelated writes.
5. **Classification**: prove “must abort” vs “could commit” vs “unknown from evidence.”
6. **Falsification pass**: pick ≥5 abort records spanning the boundary (a couple you call necessary, a couple unnecessary, and any record where the decisive comparison is an equality) and for each one print the actual per-key history and walk through the predicate by hand. If a hand-walk disagrees with the script, the script is wrong — fix it before finalizing; do not just record that the numbers “look consistent.” Also compute the classification under one plausible alternative reading of the rule and report how many ids differ, so the answer is not the first heuristic you wrote down.
7. **Output**: dedupe ids, sort if required, write exact format, and verify mechanically (parse back, check sorted/unique/all-int/type).
## Common Pitfalls
- **Treating per-key counters as global order.**
- **Using file row order as time order without justification.**
- **Calling something ‘unnecessary’ without exhibiting a safe order consistent with evidence.**
- **Reducing a protocol rule to interval membership in a list of other transactions’ writes** — that silently drops the recorded current-version and commit-timestamp fields that the protocol actually compares.
- **Confirmatory validation**: spot-checking that the script printed the numbers you expected, instead of trying to falsify your own rule with hand-computed boundary cases.
## Tutorial (source of truth)
(tutorial body omitted per config)
