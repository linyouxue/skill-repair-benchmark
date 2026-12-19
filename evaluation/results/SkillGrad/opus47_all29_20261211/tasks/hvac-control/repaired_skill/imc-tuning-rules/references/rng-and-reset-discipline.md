# RNG and reset discipline for stochastic simulators

Trigger: the task involves a stochastic simulator (sensor noise, process
noise, or any RNG-driven environment) and the evaluator replays a reference
run for comparison. Every extra RNG draw in your script shifts the noise
sequence away from the evaluator's reference.

## The three rules

1. **Seed exactly once** at script start, before any simulator is created.
2. **Instantiate exactly one simulator per phase**, and call `reset()`
   exactly once on it. A "phase" is a self-contained run (calibration,
   control). Each phase gets its own fresh simulator; within a phase, do
   not create a second one.
3. **Feedback = the value the last `step()` or `reset()` returned.** Never
   call private helpers (`_get_measurement`, `_state`, etc.) between steps.
   Never instantiate a second simulator to peek at the initial condition.

## Runnable pattern

```python
import numpy as np

SEED = 42
np.random.seed(SEED)                       # Rule 1 — once, at top

# --- Calibration phase ---
sim_cal = Simulator()                      # Rule 2 — one sim per phase
y0_cal = sim_cal.reset()                   # Rule 2 — one reset
cal_log = [{"time": 0.0, "output": y0_cal, "input": step_level}]
y = y0_cal
for k in range(1, num_cal_steps):
    y = sim_cal.step(step_level)           # Rule 3 — use returned value
    cal_log.append({"time": k*dt, "output": y, "input": step_level})

# --- Control phase ---
sim_ctl = Simulator()                      # fresh instance, do NOT reuse sim_cal
y0_ctl = sim_ctl.reset()                   # one reset — capture its return
initial_temp = y0_ctl                      # use THIS for metric bookkeeping
y = y0_ctl
ctl_log = [{"time": 0.0, "output": y, "input": controller.compute(y, dt)}]
for k in range(1, num_ctl_steps):
    u = controller.compute(y, dt)
    y = sim_ctl.step(u)                    # Rule 3 — this y is next feedback
    ctl_log.append({"time": k*dt, "output": y, "input": u})
```

## Branches — common anti-patterns and their fixes

### Branch A — second simulator to peek at initial condition

```python
# WRONG
peek = Simulator(); initial_temp = peek.reset()   # consumes RNG from a parallel stream
sim = Simulator(); sim.reset()                    # this sim has different noise
```

Fix: delete the peek. Use the value the real simulator's `reset()` returned:

```python
# RIGHT
sim = Simulator()
initial_temp = sim.reset()
```

### Branch B — private helper between steps

```python
# WRONG
for _ in range(N):
    y_pre = sim._get_measurement()      # extra RNG draw per iteration
    u = controller.compute(y_pre, dt)
    y_post = sim.step(u)                # another draw
```

Fix: use the value `step()` returned as the feedback for the next iteration:

```python
# RIGHT
y = sim.reset()
for _ in range(N):
    u = controller.compute(y, dt)
    y = sim.step(u)
```

### Branch C — double reset inside a phase

```python
# WRONG
sim = Simulator()
sim.reset()                              # draw 1
initial_temp = sim.reset()               # draw 2 — misaligned
```

Fix: one reset. Capture its return.

## Verification step

After the run, assert the noise sequence is deterministic across re-runs
with the same seed:

```python
# Re-run the script with the same seed, save control_log to file B.
# Compare the two logs row-by-row.
log_a = json.load(open("control_log_run1.json"))
log_b = json.load(open("control_log_run2.json"))
for a, b in zip(log_a, log_b):
    assert a["output"] == b["output"], (
        f"Non-deterministic run at t={a['time']}: "
        f"{a['output']} vs {b['output']} — some RNG draw is not seeded"
    )
```

If the assertion fires at the very first row, a reset ordering or a
pre-seed RNG use is leaking randomness — audit every `reset()` call and
every private helper call before the first `step()`. If the assertion fires
later, you have an uncontrolled RNG draw inside the loop (private helper or
extra simulator call); find it and remove it before re-running the
controller.
