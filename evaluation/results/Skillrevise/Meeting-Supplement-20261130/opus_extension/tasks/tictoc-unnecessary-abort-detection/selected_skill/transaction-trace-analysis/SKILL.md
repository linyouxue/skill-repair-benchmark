# Transaction Trace Abort-Necessity Analysis

## Purpose
Classify aborts in a concurrency-control trace as necessary or unnecessary by jointly reasoning about per-key version timestamps AND the per-key access counter that orders in-flight reads with respect to committed overwrites. Produce an auditable, deduped, sorted list of transaction ids in the task-specified JSON file.

## When to Use
When a task supplies trace tables (TSV/CSV or similar) describing writes, validations, and aborts with per-key version fields and a per-key access/sequence counter, and asks you to identify aborts that were avoidable under the declared concurrency-control rule. Applies whenever the trace exposes both a version timestamp field and a per-key monotonic access counter shared between read-time and write-time observations.

## Procedure
- Discover schema
- List every column in every provided file. Identify, from the task text: the per-key version field (e.g. write timestamp), the candidate commit timestamp, and the per-key access counter. Record whether the counter is per-key or global; do not assume.
- Expected evidence: a written mapping {role -> column name} for each file. If any required role is unmapped, stop and re-read the task before proceeding.
- Build two ledgers
- Per-key timeline: for each key, the ordered set of committed writes with (new_wts, ats_at_write, committing_txn).
- Per-abort record: for each abort row, (txn, key, local_wts, current_wts, commit_ts, ats_at_abort).
- Expected evidence: ledgers are indexable by key.
- Decide per-abort necessity using BOTH signals
- Version check: an overwrite w on key is version-conflicting with this abort iff local_wts < w.new_wts <= commit_ts. If no such w exists in the per-key timeline, the version signal says the read is still valid at commit_ts.
- Counter check: the read that produced local_wts occurred at some access-counter value A_read with A_read <= ats_at_abort. An overwrite w interleaves between the read and the abort iff ats_at_write(w) is strictly greater than the counter value at which the read observed the key and strictly less than or equal to ats_at_abort. Use the task-declared counter semantics; do not substitute row order.
- Classification rule (abort-level): an abort is unnecessary iff BOTH (a) no version-conflicting overwrite exists in (local_wts, commit_ts], AND (b) no counter-interleaving overwrite exists between the read observation and ats_at_abort. If either (a) or (b) fails, the abort is necessary.
- Transaction-level rule (when required by the task): a transaction is unnecessarily aborted iff every abort record attributed to that transaction is unnecessary under the abort-level rule.
- Fallback: when counter evidence is ambiguous (e.g. the read's counter value is not directly recoverable), reconstruct the tightest bounds you can from ats_at_write entries and ats_at_abort; if still ambiguous, default to "necessary" (conservative).
- Verify before finalizing
- Reload the produced JSON file from the task-specified output path. Assert: top-level is a JSON array; every element is a non-negative integer; the array is strictly ascending (which implies deduped).
- Sample audit: pick at least 3 ids classified as unnecessary and 3 aborts classified as necessary; for each, print the per-key timeline slice and the version+counter check that justifies the label. If any sample fails its own rule, revisit step 3 before emitting.
- Emit output
- Write the JSON array to the exact path specified by the task. Do not switch paths silently; if the write fails, diagnose permissions/mounts rather than relocating.

## Constraints / Pitfalls
- Do not classify any abort as unnecessary using the version-interval check alone; the per-key access counter is a required second signal when the task exposes it.
- Do not treat a per-key counter as a global clock, and do not treat file row order as time order.
- Do not declare completion after spot-checking formatting only; the verify checkpoint must include a counter-based re-check of sampled classifications.
- When evidence is incomplete or ambiguous, prefer the conservative label (necessary) rather than asserting unnecessary.
- Keep the decision rule expressed in terms of task-declared field roles, not hard-coded column names from any one trace.