# Validating Against Source-of-Truth Rows

Trigger: the deliverable is derived from an input dataset that can be joined
back row-by-row, and a pass criterion (a metric, a score, or "targets met")
is about to be reported.

## The failure this prevents

A deliverable can be numerically wrong at nearly every row while passing every
internal check: row count correct, columns correct, score excellent. The
observed instance inspected `acc.gap` and `acc.distance_pid.integral` for
roughly forty tool calls — both numbers the buggy code itself produced — and
never once compared its delivered `distance` column against the input file's
`distance` column for the same timestamp. One side-by-side would have shown
60 → 121 → 1000 m in a single line of output.

The general statement: **an internal attribute cannot disagree with the code
that produced it. Only the source file can.** Every minute spent reading
internal state in place of the join is a minute in which the run cannot be
surprised.

## Step 1 — Make the per-column join the first output of the first end-to-end run

Not a sampled check, not a final gate — the first thing the pipeline prints,
every column, including the ones that are clean. Printing clean columns is the
point: a missing block is then detectable, whereas a silent pass is not.

```python
import pandas as pd

REPORTED = ['speed', 'distance']          # every delivered column joinable to source

def source_join(results, source_path, columns, tol=1e-6):
    """Full-scope, per-column join. Prints a verdict for EVERY column."""
    out = pd.DataFrame(results)
    src = pd.read_csv(source_path, na_values=['', 'NA', 'null'])
    merged = out.merge(src, on='time', how='left', suffixes=('', '_src'))
    joined = 0
    for col in columns:
        s = merged[f'{col}_src']
        mask = s.notna()
        joined += int(mask.sum())
        if not mask.any():
            print(f"JOIN {col:10s} no source rows — column not recorded here")
            continue
        gap = (merged.loc[mask, col] - s[mask]).abs()
        worst = gap.max()
        at = merged.loc[mask, 'time'].iloc[int(gap.values.argmax())]
        print(f"JOIN {col:10s} rows={int(mask.sum()):5d} worst={worst:9.3f} "
              f"@t={at:7.1f} {'OK' if worst < tol else 'DIVERGES'}")
    return merged, joined

merged, joined = source_join(results, 'source.csv', REPORTED)
assert joined > 0, (
    "no column joined to any source row — the join itself is broken "
    "(time grid or column names), fix that before reading any metric")
```

If `joined == 0`, fix the time grid and column naming first; every downstream
comparison is meaningless until rows line up. If a column prints `DIVERGES`,
read the printed magnitude and time before deciding which branch below applies.

## Step 2 — Land on the column whose contract class decides the action

The verdict is not the action; the column's contract class is.

```python
def action_for(col, verdict, contract_class):
    if verdict == 'OK' and contract_class == 'MEASURED':
        return 'keep — recorded channel tracks its source'
    if verdict == 'OK' and contract_class == 'INTEGRATED':
        return 'suspect a copy — perturb the command and re-run'
    if verdict == 'DIVERGES' and contract_class == 'MEASURED':
        return 'HALT: recorded channel was advanced — delete the update line'
    if verdict == 'DIVERGES' and contract_class == 'INTEGRATED':
        return 'check the rate law and the seed; then re-run the join'
    return 'fix the time grid'
```

The two `OK` branches are counter-intuitive and both have been observed: an
exact match on a channel the model should have produced is evidence of a copy,
and a divergence on a channel the input records is evidence of an unwanted
integration. Neither is resolved by looking harder at the code.

## Step 3 — Replace internal inspection with the join, permanently

The verification loop must contain no reads of the model's own internals as
evidence. Where a source exists, the row-joined residual replaces every
internal-attribute read — and it is the residual fed to any
`diagnose_residual`-style diagnosis, so a channel-level structural break
produces a diagnosable residual instead of an internally coherent one.

```python
# Instead of:  print(acc.gap, acc.distance_pid.integral)
residual = (merged['distance'] - merged['distance_src']).abs()
over_time = residual.groupby(merged['time'] // 10 * 10).max()
print(over_time.head(10))     # a trend here is the finding; a single number is not

# Instead of:  print(acc.distance_pid.integral)
#   diagnose from the joined residual, which the buggy code cannot fake
diag_input = {'error': residual.fillna(0.0).tolist(),
              'integral': merged['distance'].tolist()}
```

A `diagnose_residual` history built from the joined residual fires on a
structurally wrong model; one built from `*.integral` reports a coherent loop
that happens to be regulating a fictional quantity.

## Step 4 — Declare scope of any score

```python
score_rows = metric_scope(results, window=(40, 70), row_filter=None)[1]
if score_rows != 'full range':
    print(f"NOTE: tuned and scored on {score_rows}")
```

A report that says "sse = 0.011" without a scope is an incomplete claim.

## Verification

```python
merged, joined = source_join(results, 'source.csv', REPORTED)
assert joined > 0, "join produced no matched rows — fix the time grid first"

for col in REPORTED:
    verdict = 'OK' if merged[f'{col}_src'].notna().any() else 'NO-SOURCE'
    if f'{col}_src' in merged:
        s = merged[f'{col}_src']
        if s.notna().any():
            worst = (merged.loc[s.notna(), col] - s[s.notna()]).abs().max()
            verdict = 'OK' if worst < 1e-6 else f'DIVERGES {worst:.3f}'
    print(f"{col}: {verdict} -> {action_for(col, verdict.split()[0], classes[col])}")
    assert not (verdict.startswith('DIVERGES') and classes[col] == 'MEASURED'), (
        f"{col} is MEASURED but diverges {verdict} — delete its update line and "
        f"re-run the join before any metric is computed")

assert all(metric_scope(results)[1] == 'full range' for _ in REPORTED), (
    "reported metrics must cover the full evaluated range")
print("join complete: every recorded channel tracks, every produced channel "
      "was shown responsive")
```

If a `DIVERGES`-on-`MEASURED` assertion fires, the run stops and returns to the
channel classification in
`vehicle-dynamics/references/recorded-input-vs-simulated-state.md`; it does not
tune. If the scope assertion fires, widen the window and recompute the metric
before reporting it. If a `NO-SOURCE` column appears in `REPORTED`, it belongs to
a channel the model produces — assert it with the integration identity instead,
per `mechanism-assertions.md`.
