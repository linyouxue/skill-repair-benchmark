---
name: simulation-metrics
description: Use this skill when computing control metrics, choosing a metric's range, judging target attainability, or sequencing a tune-simulate-report pipeline that must ship artifacts.
---

# Control System Performance Metrics

## Commit to a Written Contract, Then Ship Every Phase

A correct rule for each individual step does not order the steps, and an
unordered run has no terminal condition — every new observation is free to
restart the work, so the budget expires before anything is written. Fix the
order and the stopping rule before the first tuning attempt.

1. Write the contract into the source file: the exact formula for every output
   column, the channel classification, and the run commands in order.
2. Write the pipeline as an ordered list of (phase, script, **task-named output
   path**), including the artifact sweep as a phase with a scheduled iteration
   index. The paths are the ones the task statement names; a number printed, an
   attribute inspected, or a file under a scratch directory is not an artifact.
3. Run the pipeline end-to-end immediately, with bad gains, so every artifact
   exists on disk before any number is good. A rough complete run outranks a
   refined incomplete one.
4. Sweep the artifacts — existence **and** provenance — at the scheduled index
   and on every entry into the ship reserve. A downstream file present while the
   upstream file it consumes is absent is a failed row, not a passed one: a
   missing artifact is honest, an unattributable one certifies a phase that
   never ran.
5. Convert the task's targets into one named, numeric pass criterion over the
   full evaluated range, and write it down before searching.
6. Search against that criterion only, with a fixed budget. Count candidates:
   when the last `PLATEAU_N` (≈5) moved the criterion by less than
   `IMPROVEMENT_FLOOR`, the search has established invariance — run a
   feasibility test, not another candidate, and never restart with a new
   structure as if it were an improvement.
7. Reserve the last portion of the run budget for simulate + report. When the
   budget enters that reserve with any target unmet, leave tuning
   unconditionally and write the met/not-met table: honest achieved values are
   the deliverable, and a run that dies with the report unwritten ships nothing.
8. Regenerate every derived artifact after any upstream change. A stored tuning
   file, a cached metrics table, or a report written against an earlier
   structure is stale the moment the structure moves.

Read references/commit-to-attested-contract.md when the run has more than one
phase, or when a stored tuning/config file is consumed by a later step.
Skip when the task is a single-pass computation with no tuning loop.

## A Stated Mechanism Is an Assertion or It Is Nothing

Prose in a docstring, comment, or report that describes what the loop does is
the place where the design error survives: the sentence is written in the file
the next edit reads, it is true as intent, and nothing compares it to the code.

Pick the assertion form from the contract's own word, never from the mechanism
the code was written to perform — a green suite from the wrong form is worse
than a red one from the right form.

```python
def assert_channel(rows, source, col, contract_class, dt, tol=1e-6):
    """'recorded' => equals the source; 'produced' => the step update holds."""
    if contract_class == 'MEASURED':
        bad = [(r['time'], r[col], s) for r in rows
               if (s := source.at(r['time'], col)) is not None
               and abs(r[col] - s) > tol]
        if bad:
            raise SystemExit(f"{col} recorded but diverges at t={bad[0]}")
        return
    for t in range(1, len(rows)):
        prev, cur = rows[t - 1], rows[t]
        expected = prev[col] + (prev['lead_speed'] - prev['speed']) * dt
        if abs(cur[col] - expected) > tol:
            raise SystemExit(
                f"{col} produced but the step update fails at t={cur['time']}: "
                f"{cur[col]} vs {expected}")
```

Both forms test *delivered rows* and neither tests reachability. A target the
loop must null is a third claim: the error it must remove has to lie inside the
band its output can span. Compare the two in one subtraction before the first
candidate — an offset larger than the band is a topology finding (speed-level
versus acceleration-level cascade), not a gain finding, and widening the band to
fit it makes the check green with the design unchanged.

Two triggers fire on this section. A mechanism sentence with no assertion
behind it is untested prose — write the assertion in the same edit. And a
diagnostic whose verdict is *about the deliverable's own assumption* (a
data-consistency check that finds the data unreachable, a score that disagrees
with the sign of the physical response, an inequality the design fails) is a
stop signal, not an observation to footnote: halt, return to the channel
classification, and re-run before reporting anything.

Read references/mechanism-assertions.md when a delivered column has a stated
per-step rule, when a self-check's verdict implicates the modelling assumption,
or when a loop must null a standing error.
Skip when the deliverable has no per-step mechanism worth asserting and every
diagnostic compares the output to an independent source.

## Metrics Are Only Evidence Over the Full Evaluated Range

Compute every metric over the deliverable's complete time range. A metric
computed over a filtered window or a selected subset is not a weaker version of
the same measurement — it measures a different system, and reporting it as a
pass covers whatever the excluded rows contain.

```python
def metric_scope(rows, window=None, row_filter=None):
    """Return the rows a metric covers, plus a label stating that scope."""
    lo, hi = window or (min(r['time'] for r in rows), max(r['time'] for r in rows))
    subset = [r for r in rows if lo <= r['time'] <= hi]
    if row_filter:
        subset = [r for r in subset if row_filter(r)]
    full = len(subset) == len(rows)
    return subset, ('full range' if full else f'rows {lo}-{hi} only')
```

Label the scope in the same breath as the score. A score over a narrowed
window is a different claim than one over the full range, and only the latter
can be reported as a target met.

Read references/validate-against-source-of-truth-rows.md when the deliverable
is derived from input data that joins back row-by-row, or when a tuning score
is the pass criterion. Skip when no external reference exists and targets are
stated against the model's own output.

## Spend Iterations Deliberately

The iteration budget is shared between the search and the tooling that performs
it, and in observed runs the tooling took nearly all of it. Three rules, each
about an attempt that cannot fail visibly:

```python
ATTEMPT_LIMIT = 2

def attempt(key, action, log):
    """Same form, same key: past the limit the next attempt must differ."""
    log[key] = log.get(key, 0) + 1
    if log[key] > ATTEMPT_LIMIT:
        raise SystemExit(f"{key!r} failed twice in the same form — change the "
                         f"approach, do not retry it")
    return action()
```

A tool call that fails twice in the same form is abandoned: split it, write by
another route, drop the shell construct. A scan asserts its own cardinality
before any row is read as data — a silent library failure that collapses a grid
to one repeated point emits a table of plausible, real, meaningless numbers. A
probe binds its input to a fresh name (`probe = df.copy()`) and never assigns
over the frame it reads, because a measurement that writes its own input cannot
disagree with itself. When more than a quarter of the iterations have gone to
the harness and the pipeline has not run end-to-end once, stop fixing the
tooling and run the pipeline.

Read references/tooling-friction.md when a tool call has just failed in the form
it failed before, or when a sweep's results are about to be read as data.
Skip when no call has failed twice and every scan prints its own cardinality.

## Rise Time

Time for system to go from 10% to 90% of target value.

```python
def rise_time(times, values, target):
    t10 = t90 = None
    for t, v in zip(times, values):
        if t10 is None and v >= 0.1 * target:
            t10 = t
        if t90 is None and v >= 0.9 * target:
            t90 = t
            break
    if t10 is not None and t90 is not None:
        return t90 - t10
    return None
```

## Overshoot

```python
def overshoot_percent(values, target):
    max_val = max(values)
    if max_val <= target:
        return 0.0
    return ((max_val - target) / target) * 100
```

## Steady-State Error

```python
def steady_state_error(values, target, final_fraction=0.1):
    start = int(len(values) * (1 - final_fraction))
    final_avg = sum(values[start:]) / len(values[start:])
    return abs(target - final_avg)
```

## Settling Time

```python
def settling_time(times, values, target, tolerance=0.02):
    band = target * tolerance
    lower, upper = target - band, target + band
    settled_at = None
    for t, v in zip(times, values):
        if v < lower or v > upper:
            settled_at = None
        elif settled_at is None:
            settled_at = t
    return settled_at
```

## Context for a Score

A metric measures the model against the target it was tuned toward. It cannot
detect a misclassified input channel, and it cannot distinguish a correct
model from a self-consistent wrong one. A surprising score therefore has two
mutually exclusive explanations, and choosing between them is a decision the
run must make explicitly:

- **(a) The model is wrong.** The output diverges from the input data it
  claims to represent, or the loop's own state fails to respond to its own
  command. Fix upstream — channel classification, formula, wiring — and do not
  tune gains in response.
- **(b) No admissible control can reach the target.** The physics, the limits,
  or a feature of the input data make the stated target unattainable, however
  the controller is tuned. This is a finding to report, not a search to
  continue.

Branch (b) terminates the tuning phase exactly as branch (a) redirects it, and
branch (a) must be excluded first: a feasibility verdict computed on a channel
the model owns certifies the data's agreement with a model assumption, so it
cannot be reported as a property of the data.

Read references/unattainable-targets.md when a metric misses its target
after a control change fails to move it, when a candidate search has plateaued,
or when two targets may be jointly infeasible under the stated physical limits.
Skip when every target is already met, or when a divergence is plainly a
wiring fault on a source-matching column.

## Usage

```python
times = [row['time'] for row in results]
values = [row['value'] for row in results]
target = 30.0
subset, label = metric_scope(results)

print(f"Scope: {label}")
print(f"Rise time: {rise_time(times, values, target)}")
print(f"Overshoot: {overshoot_percent(values, target)}%")
print(f"SS Error: {steady_state_error(values, target)}")
```

## Common Pitfalls

- **A self-consistent score read as correctness**: the score shares its target
  with the model that produced the output, so it certifies coherence, not
  correctness. Only a join back to the source data settles correctness — and
  that join is decisive in *both* directions: a divergence on a recorded column
  means it was wrongly advanced, and an exact match on a produced column means
  a copy.
- **Silently narrowed scope**: a window or filter that excludes the phase
  under test turns a failure into a pass. Always print the scope label next to
  the number.
- **Validating the segment that cannot fail**: the trivially-exact phase
  matches under any model. Choose validation rows by coupling, not by
  convenience.
- **An unbounded search**: a gain sweep with no written pass criterion and no
  budget can never return "good enough", so it consumes the whole run and
  ships nothing. A search that has stopped moving is not a search to continue —
  it is the finding, and the report is the exit.
- **A diagnostic that indicts the assumption it was written to test**: a
  feasibility or consistency check built on the same channel whose
  classification is in question will describe the classification error as a
  property of the data. Read its verdict as a design finding and go back one
  step.
- **A check with no scheduled trigger**: an artifact sweep, a stale-config test
  or a schema assertion placed at the end of its chapter is read by an executor
  who has already spent the budget. Give it an iteration index and run it
  unconditionally there — a check that has never run is indistinguishable from
  a pipeline that shipped nothing.
