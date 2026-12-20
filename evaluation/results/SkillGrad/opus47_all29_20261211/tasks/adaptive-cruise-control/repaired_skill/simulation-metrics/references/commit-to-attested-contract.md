# Sequencing a Multi-Phase Pipeline and Keeping Derived Artifacts Fresh

Trigger: the deliverable is produced by more than one phase (a tuner that
writes a gains file, a simulation that consumes it, a report that consumes the
simulation output), and the run has a finite budget.

## The failure this prevents

Each phase is implemented correctly and the run still ships nothing. Four
distinct mechanisms have produced this outcome, which is why the entry is about
the absence of a *scheduled* stopping structure rather than about any one
mechanism:

1. No end-to-end run at all — the tuner is re-run, its output is inspected
   inline, a structure is improved, and the loop repeats until the budget
   closes.
2. Stale artifacts carried forward — the generated config predates the last
   structural change, and the simulation reads gains for code that no longer
   exists.
3. **The artifact exists, on the wrong path** — the output is written to a
   scratch directory for inspection and never promoted to the working
   directory, so an end-to-end run occurred, a file exists, and the graded path
   is empty.
4. **One phase short, and the sweep that would have said so never ran.** The
   final listing was missing exactly the artifacts of the last two phases. The
   existence/schema check was written, correct, and never executed once in sixty
   iterations, because it sat at the end of this chapter as a closing ritual —
   with no iteration index, no slot in the budget, and nothing that said it runs
   *before* any further tuning.

The missing element across all four is a stopping structure: order, an exact
destination per artifact, and a check that has a scheduled trigger rather than a
natural place at the bottom of a page. The executor reads a chapter top-to-bottom
after the budget is spent; a block at the end is read by someone who has already
lost.

## Step 1 — Declare the pipeline, including the sweep, with task-named paths

The paths in this list are the paths the task statement names, not where it is
convenient to write. A scratch path, a temporary directory, or a stdout print is
not a deliverable location. The sweep is a phase like any other: it has a script
and it runs at a scheduled index.

```python
TASK_OUTPUT_PATH = {
    'tune':     'gains.yaml',        # verbatim from the task statement
    'simulate': 'results.csv',
    'report':   'report.md',
}

PIPELINE = [
    ('tune',          'tuner.py',     TASK_OUTPUT_PATH['tune']),
    ('simulate',      'simulate.py',  TASK_OUTPUT_PATH['simulate']),
    ('ARTIFACT_SWEEP', 'verify.py',   None),        # runs at SWEEP_AT indices
    ('report',        'report.py',    TASK_OUTPUT_PATH['report']),
]

SWEEP_AT = (1,)      # iteration index after the first end-to-end pass
```

The sweep is not the closing ritual of this chapter; it is a phase with an index.
A sweep that has never run is indistinguishable, from the outside, from a pipeline
that shipped nothing — which is exactly the state of a run that reaches its
iteration cap with two artifacts absent.

## Step 2 — Run it end-to-end before the numbers are good

The first full pass exists to create the artifacts and expose the contract
mismatches (column order, row count, units). Run it with whatever gains the
tuner currently holds, even bad ones. Start from the first absent artifact and
work forward; never re-run an earlier phase while a later artifact is missing.
An early crash here is the cheapest information in the run.

A scratch file used for inspection during this pass must be copied or
regenerated at the deliverable path before the phase closes. The rule that
separates a run like this from a shipped one: **a number printed to stdout, a
file in a scratch directory, or an attribute inspected in a REPL is not an
artifact.**

## Step 3 — Invalidate downstream artifacts on any upstream change

The stale-config trap is specific and silent: the controller structure changes,
the tuner is not re-run, and the simulation reads a gains file from a run the
executor already knows is bad. Nothing in the output marks the file as old.

```python
def config_is_current(config_path, controller_sources):
    """The gains file must be newer than every file that defines the controller."""
    if not os.path.exists(config_path):
        return False
    stamp = os.path.getmtime(config_path)
    return all(os.path.getmtime(src) <= stamp for src in controller_sources)
```

On this check failing, the corrective action is fixed: re-run the tuner once
from scratch and overwrite the config. Never hand-edit the file to patch it to
the current structure — a hand-edited gains file has no provenance and cannot
be reproduced.

## Step 4 — Bound the search, and reserve budget for shipping

The tuner's exit is not the run's exit. A tuner that stops because its budget
closed hands off to simulate and report; it does not hand back to a fresh
search. So two gates exist, at different levels: one inside the sweep, one over
the whole run.

```python
SHIP_RESERVE = 0.20          # fraction of the run budget held back for shipping

def accepts(cost, best_cost, iter_index, max_iters, improvement_floor):
    """Tuner-level exit. All three exits proceed to simulate + report."""
    if cost <= CRITERION['target']:
        return True, 'criterion met'
    if iter_index >= max_iters:
        return True, 'budget closed'
    if best_cost is not None and (best_cost - cost) < improvement_floor:
        return True, 'no improvement'
    return False, 'searching'

def must_ship(iter_index, max_iters, unmet_targets):
    """Run-level gate, above the tuning budget."""
    return iter_index >= max_iters * (1 - SHIP_RESERVE) and bool(unmet_targets)
```

When `must_ship` returns True, the tuning phase ends unconditionally: sweep, run
simulate, then report. A met/not-met table containing honest achieved values and
a named cause is a complete deliverable; a run that dies at the iteration cap
with every target unmet and the report unwritten scores exactly as much as a run
that wrote nothing.

## Step 5 — The scheduled sweep: existence *and* provenance

Run this as its own script at every index in `SWEEP_AT` and again on every entry
into the ship reserve — not after the report, not when convenient. Two rows of
evidence, and the second is the one an existence check cannot give:

```python
PRODUCED_BY = {                     # artifact -> the phase that legitimately makes it
    TASK_OUTPUT_PATH['tune']:     'tune',
    TASK_OUTPUT_PATH['simulate']: 'simulate',
    TASK_OUTPUT_PATH['report']:   'report',
}
UPSTREAM = {                        # artifact -> inputs that must exist beside it
    TASK_OUTPUT_PATH['simulate']: [TASK_OUTPUT_PATH['tune']],
    TASK_OUTPUT_PATH['report']:   [TASK_OUTPUT_PATH['simulate']],
}

def artifact_sweep(paths, exists, upstream):
    """Existence plus provenance. A downstream file without its input FAILS."""
    rows, failed = [], []
    for name, out in paths.items():
        present = exists(out)
        absent_up = [u for u in upstream.get(out, []) if not exists(u)]
        status = ('ok' if present and not absent_up
                  else 'absent' if not present
                  else 'ORPHANED')
        rows.append((name, present, absent_up, status))
        if status != 'ok':
            failed.append(name)
        print(f"SWEEP {name:12s} present={present!s:5s} "
              f"upstream_missing={absent_up} -> {status}")
    return rows, failed

rows, failed = artifact_sweep(TASK_OUTPUT_PATH, os.path.exists, UPSTREAM)
assert not failed, f"pipeline owes: {failed} — run the earliest missing phase"
```

`ORPHANED` is the verdict the existence check cannot express, and it is the
worse signal of the two. A downstream artifact present while its declared
upstream input is absent refutes the artifact outright: if the simulation's
loader raises on a missing config, a results file on disk cannot have been
produced from the config the task requires. Observed exactly that — a results
CSV present beside a missing gains file — which certifies a phase that did not
legitimately run. A missing file is honest; a file with no provenance is a
completed phase in appearance only. Report it as failed, not as one ticked box.

## Verification

```python
rows, failed = artifact_sweep(TASK_OUTPUT_PATH, os.path.exists, UPSTREAM)
assert not failed, f"pipeline incomplete, still owes: {failed}"

for name, out in TASK_OUTPUT_PATH.items():
    assert os.path.dirname(os.path.abspath(out)) == os.getcwd(), (
        f"{name} wrote to {out}, outside the working directory — promote it "
        f"to the task-named path, then re-run every later phase")

assert config_is_current(TASK_OUTPUT_PATH['tune'], STRUCTURE), (
    "stale tuning file — re-run the tuner once, overwrite, then re-run every "
    "later phase in order")

rows_out = read_rows(TASK_OUTPUT_PATH['simulate'])
assert len(rows_out) == EXPECTED_ROWS, (
    f"row count {len(rows_out)} != {EXPECTED_ROWS}: fix the time grid before reporting")
print("pipeline complete: config current, provenance intact, all artifacts at task paths")
```

If an assertion fires, do not start a new tuning round. An `absent` row means run
the earliest missing phase and continue forward from it; an `ORPHANED` row means
the upstream phase did not really run — regenerate the upstream artifact and
re-run every phase after it, because the downstream file cannot be trusted;
if the artifact exists but outside the working directory, copy or regenerate it
at the task path and re-run the later phases against that copy; if the row-count
assertion fires, fix the simulation's time grid and re-run simulate then report
in that order.
