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
| Settling the equality boundary, the record-vs-transaction unit, and sentinel records | [validation-and-abort-records.md](references/validation-and-abort-records.md#unit-of-the-answer-one-bad-record-vetoes-a-transaction) |
| Deciding whether the chosen timestamp is fixed or movable, and reading collision values | [timestamp-and-ordering-fields.md](references/timestamp-and-ordering-fields.md#is-the-chosen-timestamp-free-or-derived) |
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
4. **Decision modeling**: re-express the protocol’s decision rule in terms of trace fields. Settle the
   interval convention (which side of an equality is “safe”), whether the chosen timestamp is fixed or
   movable, and which unit (record vs transaction) the deliverable asks for.
5. **Classification**: prove “must abort” vs “could commit” vs “unknown from evidence.” Sort each key’s
   history once and bisect per record; never rescan a history per record.
6. **Anomaly triage**: handle sentinels, absent identifiers and counter oddities with one stated rule each
   (see [evidence-quality-and-uncertainty.md](references/evidence-quality-and-uncertainty.md#anomaly-triage-do-not-let-a-broken-record-flip-a-verdict)).
7. **Audit**: sweep the ambiguity axes, count how many ids each variant flips, pin each axis to evidence,
   re-derive with an independent formulation, then state the policy in one sentence.
8. **Output**: dedupe ids, sort if required, write exact format.

## Common Pitfalls

- **Treating per-key counters as global order.**
- **Using file row order as time order without justification.**
- **Calling something ‘unnecessary’ without exhibiting a safe order consistent with evidence.**
- **Comparing against the *latest* version instead of the *first successor*.** When a read-validity check
  fails, the trace’s “current” version field is the newest value, but the reader’s read only becomes stale
  if a write lands *between what it read and its chosen serialization point*. Scan the full per-key history
  for the first write after the observed version and compare *that* to the chosen timestamp. See
  [validation-and-abort-records.md](references/validation-and-abort-records.md#successor-vs-latest-the-most-common-misclassification).
- **Classifying at the wrong unit.** A transaction may have several failed records at one chosen
  timestamp; decide whether the output is per record or per transaction (and whether one genuinely
  necessary record forces the whole abort) before emitting ids. **Inspect the shape first**: group abort
  records by txn and measure how many share a single chosen timestamp vs how many spread across several
  (separate attempts). The veto rule (“all records clean”) applies within one attempt; across attempts,
  the correct rule is “at least one attempt is clean”. Mixing records from different attempts into a
  single veto decision is a frequent undercount of spurious aborts.
- **Leaving the equality boundary to taste.** A version is current on `[L, n)`, closed at `L` and open at
  `n`, so a superseder at exactly the chosen point already ended the read version’s validity. Decide it
  once, from that interval shape; do not flip it per record. Dense timestamps make this case common, so an
  unprincipled choice moves a large share of the answer. See
  [validation-and-abort-records.md](references/validation-and-abort-records.md#why-equality-lands-on-the-necessary-side-do-not-leave-it-to-taste).
- **Assuming an unrecorded field is a precondition.** If `rts`/read-validity metadata is missing from the
  trace (or the task says it is not needed), the decision must not depend on it — check whether the failing
  predicate is independent of that field instead of inventing a requirement.
- **Letting `get(key, default)` decide.** Records with sentinel versions, absent identifiers, or a
  “current” value equal to the transaction’s own timestamp are schema cases; give each an explicit rule and
  report them, rather than defaulting silently and asymmetrically.
- **Confusing other predicates for stale reads.** The successor-vs-chosen-point procedure classifies the
  “version I read is no longer current” predicate, which by construction has `current != local`. Records
  where `current == local` (or records whose row shape clearly encodes a different predicate) are not
  stale-read failures; keep them from vetoing a transaction and from being reported as spurious stale
  reads unless the schema explicitly repurposes the row.
