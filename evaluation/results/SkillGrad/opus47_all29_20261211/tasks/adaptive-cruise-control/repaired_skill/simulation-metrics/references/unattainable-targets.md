# Unattainable Targets: Feasibility Test and the Not-Met Report

Trigger: a target metric has not moved after the controller structure was
changed and its gains were swept, a candidate search has stopped moving, the run
budget is entering its final portion with a target still unmet, and the
deliverable still has to be written.

## The failure this prevents

The executor diagnoses the infeasibility correctly — the input data contains a
feature no admissible control can survive — and then treats that correct
diagnosis as a reason to keep searching. The budget expires with the diagnosis
made and nothing shipped. The diagnosis is the deliverable; the search is what
was consuming the budget.

The inverse misuse is equally expensive: run the same feasibility test on a
channel the model owns, against a reference trajectory that ignores the
deliverable's own response, and it will find the data "unreachable" — which is
the classification error wearing the costume of a data finding.

The observed form is the first one, in its plainest shape: forty candidate gain
sets, each reporting the same overshoot (6.5–8.6% against a < 5% target), the
same distance error (18–21 m against < 2 m), and the same minimum distance,
pinned to the digit. The numbers were printed forty times and never read as a
blocker. A search whose objective is flat across a wide region has not found a
promising region to refine — it has established that the objective is invariant
to those parameters.

## Step 0 — Three ways into the report path, and all are mandatory exits

The report is not only for a completed feasibility proof. It fires on any of:

```python
SHIP_RESERVE_START = 0.8
PLATEAU_N = 5               # candidates over which the criterion must move
IMPROVEMENT_FLOOR = 1e-3    # relative movement that counts as an improvement

def plateau(cost_history, n=PLATEAU_N, floor=IMPROVEMENT_FLOOR):
    """True when the last n candidates left the pass criterion unchanged."""
    if len(cost_history) < n + 1:
        return False
    recent = cost_history[-(n + 1):]
    best = min(recent)
    return (recent[0] - best) < floor * max(abs(recent[0]), 1e-9)

def enter_report_path(iter_index, max_iters, unmet, cost_history=None,
                      verdict=None):
    """The report is entered on a finding, a plateau, OR on budget."""
    if verdict == 'unattainable on this input':
        return True, 'feasibility finding'
    if cost_history is not None and plateau(cost_history):
        return True, 'search plateau'
    in_reserve = iter_index >= max_iters * SHIP_RESERVE_START
    if in_reserve and unmet:
        return True, 'budget reserve entered with unmet targets'
    return False, ''
```

A plateau of five candidates is the threshold; the observed run reached forty,
so thirty-five of its samples bought nothing and consumed the remaining budget.
Waiting for a rigorous infeasibility proof before writing anything is how a run
reaches the iteration cap with every target unmet and no report. Achieved values
measured, honestly reported, with an argued cause, are a complete deliverable
even when the proof is partial.

## Step 1 — The precondition: run the feasibility test on an INPUT-class channel only

The feasibility test compares what the data *demands* against a hard limit in
the contract. That sentence only means something when the demand is external.
Computed on a channel the command drives, the "demand" is the deliverable's own
output reflected back, and the test measures the data against a model
assumption.

```python
def feasibility_scope(check_inputs, owned_channels):
    """A verdict on a command-owned channel is a design finding, not a data one."""
    if check_inputs & owned_channels:
        return 'blocked'      # classify correctly and re-run first
    return 'reportable'
```

If the scope is `blocked`, do not report the test as evidence about the data.
Note the ordering: a report entered on budget or on a plateau does not wait for
this precondition — it reports the achieved numbers and names the suspected
cause as unconfirmed. The precondition gates the *claim that the data makes the
target impossible*, not the act of shipping.

## Step 2 — Read the plateau's two signatures before concluding

A plateau is a prompt to measure, not yet a verdict. Two readings separate an
architecture constant from a data floor, and each takes one comparison.

```python
def floor_is_from_data(attained_min, input_series, tol=1e-9):
    """A minimum that equals a minimum in the input data to the digit is inherited."""
    hits = [t for t, v in input_series if abs(v - attained_min) <= tol]
    return bool(hits), hits          # hits[0] is the event that produces it

def authority_margin(required_correction, band, direction):
    """A steady-state offset larger than the output band is an architecture constant."""
    low, high = band
    reach = (high - 0.0) if direction > 0 else (0.0 - low)
    return required_correction - reach      # > 0 means unreachable by any gain
```

- **An attained minimum identical to a minimum present in the input data.**
  It does not move under gain changes because the gains cannot move it: it is
  inherited from the recorded trajectory (typically one hard event where the
  separation collapses), not produced by the controller. Report it as a
  `floor_conflicts` cause naming that event, and stop asking the tuner to beat
  it.
- **A steady-state error with a non-zero floor under a *clamped speed-level*
  correction.** Compare the structural offset against the clamp band in one
  subtraction: an offset larger than the band's reach is unreachable by any gain
  inside that band, and the finding is `authority-limited`, not `tuning` (see
  `mechanism-assertions.md`'s `assert_authority` and
  `pid-controller/references/anti-windup-scope.md`).

Both readings are findings about the design; neither is a reason to widen the
band, and neither is a reason to keep sampling.

## Step 3 — Separate "the model is wrong" from "the target is impossible"

The two explanations for a missed target look identical in the score. Distinguish
them by testing whether any admissible input would change the outcome, not by
trying another gain set.

```python
def is_infeasible(observed, limits, policy):
    """Test whether the target can be met by ANY admissible control."""
    required = observed['peak_decel_required']
    available = limits['max_decel']
    demand_exceeds = required > available

    gap_floor = policy['min_gap']
    data_floor = observed['min_input_gap']     # from an INPUT-class channel
    floor_conflicts = data_floor < gap_floor

    if demand_exceeds or floor_conflicts:
        return True, {'needs': required, 'has': available,
                      'gap_needed': gap_floor, 'gap_observed': data_floor}
    return False, {}
```

Each clause compares a quantity the data demands against a hard limit in the
contract. If either clause fires, no gain tuple satisfies the target. A minimum
distance already below the policy floor in the *input* is a direct
`floor_conflicts`: that test would have fired on the very first scan, and it is
gated behind a trigger rather than run once at the start.

## Step 4 — Branch, and let the branch decide the next action

```python
enter, reason = enter_report_path(iter_index, max_iters, unmet, cost_history)
if feasibility_scope(check_inputs, owned_channels) == 'blocked':
    next_action = 'reclassify channels, re-run pipeline, then re-test'
elif enter and infeasible:
    verdict, next_action = 'unattainable on this input', 'write the not-met report'
elif enter:
    verdict, next_action = reason, 'write the not-met report'
else:
    verdict, next_action = 'attainable but not attained', 'fix wiring or bounded search'
print(f"{verdict} -> {next_action}: {evidence}")
```

Once the report path is entered, the tuning phase is over: run the pipeline once
on the current configuration and write the report. Re-entering the tuner after
this print is the exact behaviour this chapter exists to stop.

## Step 5 — Report shape for unmet targets

Every target appears in one table, with the achieved value over the full range
and the specific data feature that prevents it. A limitation without a number
and a time window is not a finding.

```python
def target_table(metrics, targets, confirmed):
    rows = []
    for name, target in targets.items():
        value = metrics[name]          # computed over the full evaluated range
        row = {'metric': name, 'target': target, 'achieved': value,
               'status': 'met' if satisfies(name, value, target) else 'not met'}
        if row['status'] == 'not met':
            row['cause'] = CAUSES[name] if confirmed else \
                f"unconfirmed — {CAUSES.get(name, 'see feasibility note')}"
        rows.append(row)
    return rows

for r in target_table(metrics, targets, confirmed):
    print(f"{r['metric']:24s} target={r['target']:>8} "
          f"achieved={r['achieved']:>8} {r['status']:8s} {r.get('cause','')}")
```

`CAUSES` entries name the mechanism quantitatively — the event's time window,
the value the data reaches there, and the limit it violates — so the report
stands as an argued finding rather than an excuse. When the cause is
unconfirmed, say so in the row; a labelled uncertainty is still a deliverable,
an unwritten report is not.

## Verification

```python
table = target_table(metrics, targets, confirmed)
unmet = [r for r in table if r['status'] == 'not met']

assert len(table) == len(targets), "a target is missing from the report table"
assert all(r.get('cause') for r in unmet), (
    "every unmet target needs a named cause (or an explicit 'unconfirmed'), "
    "re-run the feasibility test")
assert all(metric_scope(results)[1] == 'full range' for _ in table), (
    "achieved values must be over the full evaluated range")
assert not confirmed or feasibility_scope(check_inputs, owned_channels) == 'reportable', (
    "feasibility verdict rests on a command-owned channel; reclassify before "
    "calling it confirmed")
assert os.path.exists(REPORT_PATH), (
    "report file absent at its deliverable path — the phase is not closed")
assert not (plateau(cost_history) and not entered_report), (
    "the search is still plateaued and the report was not written — write it now")

print(f"reported {len(table)} targets, {len(unmet)} unattainable on this input")
```

If the cause assertion fires, expand `CAUSES` from the feasibility evidence or
mark the row unconfirmed; do not delete the row. If the range assertion fires,
recompute the achieved values over the complete range and regenerate the table.
If the scope assertion fires, downgrade the causes to unconfirmed rather than
stopping — shipping the honest numbers beats proving the cause. If the file
assertion fires, write the report at the task-named path before doing anything
else; a report in a scratch directory is not a deliverable. If the plateau
assertion fires, no further candidate is admissible: write the table with the
best achieved values so far and the diagnosis of whichever signature Step 2
found.
