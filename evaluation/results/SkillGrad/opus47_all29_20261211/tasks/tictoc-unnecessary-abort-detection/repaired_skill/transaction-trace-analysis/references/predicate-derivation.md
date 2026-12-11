# Predicate Derivation And Falsification

Use this chapter when a task asks you to label entities (necessary/unnecessary abort, safe/unsafe commit, stale/fresh read) from a typed table, and the label depends on an inequality over two or more columns. The failure it prevents: a predicate written from the task's prose, evaluated on a lossy aggregate, then "verified" only where it agrees with the correct rule.

## 1. Build the decision predicate from the dictionary, not from the prompt

Every task ships two descriptions of the same data: the prompt's prose and the file's columns. The prose is a summary written for a human; the columns are what the checker graded. Bind them.

For each column in each input file, record one line:

```text
column | normalized meaning | scope | sampled_at | orders what | role in the predicate
```

`sampled_at` is `pre-decision` when the transaction held that value at its own decision point, and `post-decision` when the value was recorded at or after the outcome was determined. `role in the predicate` takes exactly one of three values:

- `decision` — the predicate reads it; cite the comparison it gates
- `join` — used only to pair rows (txn id, key id)
- `unused` — plus a one-sentence reason it is uninformative for *this* label

An `unused` entry without a reason is a defect. Default treatment of an unconsulted column is "the predicate is incomplete", not "the column is noise": the field a validator actually compares is frequently not the field the prose names.

```python
columns = load_dictionary("dict.txt")        # column -> meaning/scope/sampled_at/orders
predicate_fields = {"version_ts", "reader_version", "commit_ts"}
audit = {c: ("decision" if c in predicate_fields else "unclassified") for c in columns}
unjudged = [c for c, role in audit.items() if role == "unclassified"]
# Runtime branch: refuse to scale the transform while any column is unaccounted for
if unjudged:
    for c in unjudged:
        raise SystemExit(f"account for column {c}: consulted, or unused + why")
```

When the prose and a column disagree about what orders what, the column wins — that is what the data encodes.

## 2. Two ordering fields on one key are not interchangeable

The most expensive version of this mistake: a key carries both a *version* timestamp (orders versions of the key) and a *per-key access counter* (orders accesses to the key). Both are monotone, both are per-key integers, and over most rows they agree — so either can be written and the result looks right on inspection.

They are not interchangeable, and the disagreement set is the only place the choice is observable:

```text
version window:  read at v, overwritten at w, reader's decision point t
                 rule says "conflict" iff v < w <= t
access order:    writer's access counter a_w vs reader's access counter a_r
                 rule says "writer already installed" iff a_w < a_r
```

These diverge exactly when `t` falls outside `[v, w]` while the access counters still put the write first (and in the mirror case). Probe the divergence set instead of sampling agreement:

```python
def classify_by_version(ver_read, ver_written, decision_ts):
    return "conflict" if ver_written <= decision_ts else "benign"

def classify_by_access(access_written, access_read):
    return "conflict" if access_written >= access_read else "benign"

divergent = [
    row for row in rows
    if classify_by_version(row.ver_read, row.ver_written, row.decision_ts)
    != classify_by_access(row.access_written, row.access_read)
]
if divergent:
    row = divergent[0]          # hand-derive this one before scaling
    hand_derivation(row)
```

Rule: when the label is a claim about *real-time order* of a read against a write, the per-key access counter is the field that speaks to it; a window over version timestamps speaks about version validity. Pick the field whose scope and ordering semantics match the property being proven. See [timestamp-and-ordering-fields.md](timestamp-and-ordering-fields.md) for scope semantics and [object-version-history.md](object-version-history.md) for the version timeline.

Counter fields sampled at abort are a trap in their own right: they carry the writer's increment, not the reader's view. See [read-version-identification.md](read-version-identification.md) before inverting any counter to recover a pre-decision value.

## 3. Never let an aggregate drop a decision field

A `key -> scalar` index is only valid when the decision reads one scalar. If the decision is `key -> (version, counter_to_compare, install_order)`, the index must carry the tuple.

```python
# Wrong: counter is destroyed, the comparison can never fire
writes_by_key = {}
for w in writes:
    writes_by_key[w.key] = w.new_version_ts

# Right: carry every field the decision cites
writes_by_key = {}
for w in writes:
    writes_by_key.setdefault(w.key, []).append(
        {"version_ts": w.new_version_ts, "access_ctr": w.ats_write, "txn": w.txn})
```

Check before writing the sweep: list the fields the predicate reads; for each, confirm it survives into the structure the sweep iterates over. A field listed in the predicate but absent from the aggregate silently forces the comparison to a constant.

## 4. Falsify before you scale

A check is only evidence if it could have failed. Four rules:

**Select separating instances, not easy ones.** Sample items where your candidate rules *disagree*, never the bulk where they agree. If the two candidates agree on the sampled id, the check proved nothing.

**Derive at least two candidates, then diff.** The candidate set should include the rule you believe and the nearest rival the prose could support.

```python
candidate_a = {r.id for r in rows if rule_a(r)}
candidate_b = {r.id for r in rows if rule_b(r)}
disagreement = candidate_a ^ candidate_b

if disagreement:
    for i in sorted(disagreement)[:2]:
        print(exhibit_history(i))   # smallest history that decides it
    raise SystemExit("rival predicates disagree — decide by hand, then rerun")
answer = candidate_a
```

If `disagreement` is empty, the choice of predicate is not load-bearing on this data and either is safe to emit. Record the size of `disagreement` in the audit trail.

**A self-contradicting diagnostic is a stop condition.** If a check prints any field value that disputes the rule's own premise — a named value disagreeing with a value your rule derived for the same record — that print is a verdict, not a data point. Halt and re-derive from the dictionary; do not patch the next branch condition and re-run.

**An unclaimed residual bucket falsifies the predicate.** Compute the rows no branch of the predicate classifies. A non-empty bucket is not an exception to exclude, not "hard to decide", and not evidence the other rows are right: it is the cheapest available proof the rule is incomplete.

```python
residual = [r for r in rows if classify(r) == UNCLAIMED]
if residual:
    for r in residual[:3]:
        print(full_field_dump(r))          # read them item by item
    raise SystemExit(
        f"{len(residual)} rows unclaimed by any branch — "
        "inspect each before scaling; asserting them away carries the error to output")
```

**Iterate by diff, not by edit.** Successive variants of a predicate are a search, and a search that never compares its own steps cannot observe them. Every new variant must be diffed against its predecessor and the symmetric-difference size reported; a variant that changes thousands of rows is a new hypothesis, not a tweak. Before the first full-dataset run, hand-derive one record the rule *includes* and a different record it *excludes*, in full field values.

## 5. Verification (post-write, prescriptive)

After writing the output, run both checks and act on the failure:

```python
written = load_output(path)
assert written == sorted(set(written)), "output not deduped/sorted"

# Membership check: both directions, on items near the boundary, not just size
included = [i for i in written][:5] + [i for i in written][-5:]
excluded = [i for i in all_ids if i not in set(written)][:5]
for i in included:
    if not predicate(record(i)):
        fail(f"included {i} fails the predicate — the fold or predicate is wrong")
for i in excluded:
    if predicate(record(i)):
        fail(f"excluded {i} passes the predicate — aggregation dropped it")
```

On failure: do not re-tune the predicate to fit the output. Re-run step 1 for the specific field the failing id implicates, re-derive on that id's rows by hand, and regenerate the whole output — a membership error found by spot check means the sweep, not the spot check, is wrong.

Format invariants (`sorted`, `unique`) are necessary and cheap; cardinality (`len`) is *correlated* with correctness and can reassure you while membership is wrong. Never treat a length in the expected band as evidence.
