# Keeping Tooling Friction from Consuming the Budget

Trigger: a tool call has just failed in the same form it failed before, or a
search/scan is about to produce a table of results you intend to read.

## The failure this prevents

The budget was lost to the harness, not to the modelling. Repeated failures from
a document/editor interface refusing several commands per call, heredoc
truncation, a file-create that refuses to overwrite, a standard-library function
that was silently unavailable (`itertools.product` missing made the grid scan
repeat a single point, unnoticed, for two full scan runs), and a probe that
assigned over its own input frame. Every one is sub-iteration-scale. Together
they consumed the run, and the correct scan finally ran with the budget gone.

Three sub-mechanisms share one shape: **an attempt that cannot fail visibly.**

1. The retried call that never converges — same form, same failure, one
   iteration each.
2. The scan that silently degenerated and was read as data — the table looked
   like a sweep, the numbers were real, the experiment had not happened.
3. The probe that assigned over its own input — the measurement wrote to the
   object it was measuring, so it cannot disagree with itself.

## Step 1 — The two-shot rule for a failing call

A call that fails twice is abandoned. The third attempt must be a **different
approach**, not the same form with more care: split the multi-command call into
one command per call, write the file by another route (a fresh path, then a
rename), or drop the shell construct (heredoc, pipe chain) for a direct write.
Record the abandonment so the same form is not reissued later in the run.

```python
ATTEMPT_LIMIT = 2

def attempt(key, action, log):
    """Same form, same key. Past the limit, the action MUST be a new approach."""
    log[key] = log.get(key, 0) + 1
    if log[key] > ATTEMPT_LIMIT:
        raise SystemExit(
            f"{key!r} failed {log[key] - 1} times in the same form — abandon it. "
            f"Change the approach: one command per call, write via a different "
            f"path, or replace the shell construct with a direct write.")
    return action()
```

The discrimination to make explicitly: a failure that is *learnable from one
occurrence* (an interface that accepts one command per call; a create that
refuses to overwrite) is a constraint to encode in the next call, not a
condition to retry. Retrying it is a decision to spend an iteration on nothing.

## Step 2 — The scan proves it was performed before its numbers are read

A sweep emits a table whether or not it swept. The only quantity that can tell
the difference is the scan's own cardinality, and it must be asserted **before**
any row is read as a result.

```python
def assert_swept(candidates, results, expected_n):
    """Cardinality self-check: run this before printing or reading the table."""
    n_cand, n_distinct, n_res = len(candidates), len(set(candidates)), len(results)
    assert n_cand == expected_n, (
        f"grid produced {n_cand} candidates, expected {expected_n} — the grid "
        f"construction collapsed; check the product/cross function exists "
        f"(a silently missing itertools.product yields one repeated point)")
    assert n_distinct == expected_n, (
        f"{n_cand} candidates but only {n_distinct} distinct — the sweep is "
        f"repeating points; a table of {n_res} rows here is not {n_res} data points")
    assert n_res == n_cand, (
        f"{n_res} results for {n_cand} candidates — rows were dropped or "
        f"appended; do not read this table")
    print(f"swept {n_cand} distinct candidates")
```

Print the line on every run, clean or not: a missing `swept N distinct
candidates` line is then itself detectable, whereas a plausible table is not.
Build the grid without a helper whose absence can be silent, or assert the
helper's presence first — `assert hasattr(itertools, 'product')` costs one line
and would have saved two scans.

## Step 3 — Probes are pure

A probe binds its input to a fresh name and never assigns over the frame it
reads. A measurement that writes its own input cannot disagree with itself —
the same shape as inspecting an internal attribute instead of joining to the
source, one level up in the tooling.

```python
def probe(df, label):
    """Read-only by construction: bind a copy, never reassign the argument."""
    src = df.copy()
    out = {'label': label, 'rows': len(src),
           'nulls': int(src.isna().sum().sum())}
    print(f"[probe {label}] {out}")
    return out            # the caller's frame is untouched

before = len(df)
probe(df, 'pre-normalisation')
assert len(df) == before, "a probe re-assigned its own input frame"
```

If a probe's second half reads the first half's output, the finding is the
probe, not the subject. Fix the probe and re-run before drawing any conclusion
from it.

## Step 4 — Branch: keep diagnosing, or go ship

```python
def next_move(iter_index, max_iters, pipeline_ran_end_to_end, friction_iters):
    """Tooling work is bounded by the ship reserve, not by curiosity."""
    if friction_iters > 0.25 * iter_index and not pipeline_ran_end_to_end:
        return 'run the pipeline end-to-end now, before touching the tooling'
    if iter_index >= max_iters * 0.5 and not pipeline_ran_end_to_end:
        return 'stop improving the tooling: run the pipeline, then fix what it reports'
    if iter_index >= max_iters * 0.8:
        return 'enter the ship reserve: sweep artifacts, then report'
    return 'continue'
```

The first branch is the one that answers this failure: more than a quarter of
the iterations spent on the harness, with the pipeline never run, means the
harness is the deliverable's obstacle. The pipeline's own error messages are
cheaper to act on than another round of probe repair.

## Verification

```python
assert log.get('failing_form') is None or log['failing_form'] <= ATTEMPT_LIMIT, (
    "a call form is still being retried past the limiter — switch approach "
    "before spending another iteration")
assert scanned_ok, (
    "the last sweep failed its cardinality self-check — the table on disk is "
    "not the experiment; rebuild the grid and re-sweep")
assert all(p['readonly'] for p in probes), (
    "a probe mutated its input frame — rebind to a copy and re-run the probe")
print(f"{friction_iters} iterations on tooling of {iter_index} total; "
      f"pipeline_end_to_end={pipeline_ran_end_to_end}")
```

If the attempt assertion fires, list the call forms already abandoned and pick an
approach not on the list. If the cardinality assertion fires, rebuild the grid
and re-sweep before reading, quoting or reporting a single row — a re-swept table
costs one iteration, a false table costs the run. If the probe assertion fires,
restore the frame from its source file and re-run the probe against a copy.
