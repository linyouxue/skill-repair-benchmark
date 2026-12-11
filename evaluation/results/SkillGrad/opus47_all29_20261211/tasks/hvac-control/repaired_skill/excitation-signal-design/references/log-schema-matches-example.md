# Matching an example log's schema exactly

Trigger: the task provides an example log file (calibration_log,
control_log, or any time-series output) with concrete rows. Use this
chapter to make sure your log's schema — field names, starting time,
first-row values, row count — matches the example before you write
downstream deliverables.

## Why this chapter exists

A control run can produce the correct physical trajectory and still fail
the evaluator because of a schema mismatch:

- First-row time does not match the example (may be `t=0`, `t=dt`, or
  `t=k·dt` where `k>1` because the log begins after a prior phase).
- First-row time is off by a **fractional** step (`t=start+dt` instead
  of `t=start` — the first row records state AFTER the first step
  rather than AT the start of the first step).
- First-row input shows the pre-step value when the example shows the
  post-step value (or vice versa).
- Field names differ by case, pluralization, or key spelling.
- Row count is off by one.

**Per-log discipline is critical.** Each log in a task has its OWN
first-row convention. A task may provide a calibration_log example that
starts at `t=0` AND a control_log example that starts at `t=30`
(because control begins after a 30 s calibration phase). Do NOT
generalize one log's convention to another in the same task — diff each
log against its own example separately.

## Procedure

### 1. Open the example and record its conventions

```python
import json

example = json.load(open("example_control_log.json"))
first = example[0]
print("keys       :", sorted(first.keys()))
print("start time :", first["time"])
print("row 0 input:", first.get("input") or first.get("heater_power") or first.get("command"))
print("row count  :", len(example))
print("dt         :", example[1]["time"] - example[0]["time"])
```

Record each of these per-log. If the task provides example rows for
both calibration_log and control_log, run step 1 for each separately
and treat the results as independent schemas.

### 2. Build your log to match THIS log's example

```python
# Generic pattern — first-row time comes from THIS log's example.
dt = example[1]["time"] - example[0]["time"]
t_start = example[0]["time"]                 # may be 0, dt, or k·dt
num_rows = len(example)

# Row 0 records the state AT t_start, BEFORE the first step is applied.
# Subsequent rows are the state after each step.
log = [{"time": t_start, "output": y_start, "input": u_start}]
y = y_start
for k in range(1, num_rows):
    y = sim.step(u)
    log.append({"time": t_start + k * dt, "output": y, "input": u})
```

### 3. Diff against the example before saving

```python
assert set(log[0].keys()) == set(example[0].keys()), (
    f"Field mismatch. Example: {set(example[0])}, mine: {set(log[0])}"
)
assert log[0]["time"] == example[0]["time"], (
    f"Start-time mismatch. Example t0={example[0]['time']}, "
    f"mine t0={log[0]['time']}. NO fractional-dt offset is acceptable: "
    f"a first sample at t=start+dt when the example is at t=start is a "
    f"schema mismatch (see Branch E), not a rounding artifact."
)
assert len(log) == len(example), (
    f"Row count mismatch. Example has {len(example)} rows, mine has {len(log)}."
)
```

## Branches

- **Branch A — my log starts at t=dt, example starts at t=0.** Prepend
  a row at `t=0` with the initial measurement (from `reset()`) and the
  first input command. Re-run the diff.
- **Branch A' (opposite-direction) — my log starts at t=0, example
  starts at t=k·dt with k>0.** REMOVE the pre-step rows you prepended
  until the first-row time matches the example. This commonly happens
  when you copied another log's convention (e.g., you added a t=0
  initial-condition row to the control_log by analogy with the
  calibration_log, but the control log begins AFTER calibration at
  t=30). Undo that cross-log analogy; each log's first row is dictated
  by its own example, not by the first row of a sibling log in the
  same task.
- **Branch B — field names differ.** Rename to the example's names
  exactly. Case matters.
- **Branch C — first-row input differs.** Decide from the example
  whether the step input is "what will be applied next" (post-step) or
  "what was applied before this measurement" (pre-step). Match it.
- **Branch D — row count differs by one.** Inspect loop bounds:
  `range(int(duration/dt))` gives N rows, `range(int(duration/dt)+1)`
  gives N+1 rows. Pick whichever gives the same count as the example.
- **Branch E — my log starts at `t=start+dt`, example starts at
  `t=start`** (half-step / fractional offset — e.g. example row 0 is at
  `t=30.0` and mine is at `t=30.5`). Your loop recorded the state
  AFTER the first control step as row 0, instead of the state AT the
  start of the first step.

  **The fix: row 0 records the pre-first-step measurement — the value
  the previous phase left on the sensor, i.e. the value `reset()`
  returned or the last calibration sample.** Subsequent rows are at
  `t=start+k·dt` for k=1,2,....

  Concretely for a task where control begins at the calibration-phase
  end timestamp (e.g. control starts at `t=30` after a 30 s
  calibration):

  ```python
  # WRONG — first row at t=start+dt
  log = []
  y = y_initial
  for k in range(num_rows):
      u = controller.compute(y, dt)
      y = sim.step(u)
      log.append({"time": t_start + (k+1)*dt, "output": y, "input": u})
  # log[0]["time"] == 30.5 ; example[0]["time"] == 30.0 → FAIL

  # RIGHT — first row at t=start
  log = [{"time": t_start,
          "output": y_initial,
          "input": controller.compute(y_initial, dt)}]
  y = y_initial
  for k in range(1, num_rows):
      u = controller.compute(y, dt)
      y = sim.step(u)
      log.append({"time": t_start + k*dt, "output": y, "input": u})
  # log[0]["time"] == 30.0 ; example[0]["time"] == 30.0 → PASS
  ```

  The first control-log row's timestamp equals the control-phase START,
  which equals the calibration-phase END — not one `dt` after it.

## Verification step

After writing the log file to disk, reload it and re-run the three
assertions above against the example. Append one line per log to
`verify_log.md`:

```
schema-diff control_log t0=30.0 vs example t0=30.0: PASS
schema-diff calibration_log t0=0.0 vs example t0=0.0: PASS
```

If any assertion fires:

1. Identify which field/row the assertion names.
2. Edit the log-building code (not the controller) to match THIS log's
   example — do not copy another log's convention in the same task,
   and do not accept a fractional-dt offset (go to Branch E).
3. Re-save, re-run the assertions, and re-append the result line to
   `verify_log.md`.

Do not finalize while any `schema-diff` line says FAIL — a mismatch
produces zero reward even when the physical trajectory is correct.
