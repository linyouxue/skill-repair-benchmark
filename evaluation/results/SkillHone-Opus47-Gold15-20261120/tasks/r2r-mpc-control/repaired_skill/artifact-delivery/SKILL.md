---
name: artifact-delivery
description: Shipping the files a task is graded on — emit a complete, schema-valid artifact set early, keep it regenerable from one command, run the consistency checks, and timebox exploratory tuning so the deliverables always exist.
---

# Delivering the Required Artifacts

## The rule this skill exists for

What is graded is the **files on disk at the end**, not the quality of the
investigation that preceded them. A correct design with no artifact scores zero;
an adequate design with valid artifacts scores. Both failure modes are common,
and the second is entirely avoidable.

Treat "there is a valid artifact set on disk right now" as an invariant that
holds from the first third of the session onward. Every later experiment must
be able to regenerate it with one command.

## Order of work

| Stage | Goal | Artifact state |
|-------|------|----------------|
| 1. Read the task | List every required file, key, length, range, duration, target | none yet |
| 2. Model | Get a linear model whose one-step prediction matches the plant | none yet |
| 3. **Baseline + emit** | Simplest design that is stable; write the runner; emit every file | **complete set on disk** |
| 4. Validate | Schema + self-consistency + stated targets | all checks pass or fail loudly |
| 5. Improve | Only the targets that are actually failing | regenerated after each change |
| 6. Close | Final regeneration, validation, `ls -l`, print the metrics | current and passing |

Do not reorder stages 3 and 5. The single most expensive mistake is to keep
improving a design that has never been written to the required filenames: the
session can end between two runs.

## The artifact contract

Before writing code, write down — literally, in the session — the contract you
are targeting. For each required file:

- exact **filename** and directory (the working directory the task uses, not a
  scratch subdirectory),
- **top-level keys** (including any literal such as a phase/type string),
- the **type** of each value: scalar, integer, vector, matrix,
- required **lengths/shapes**, and which dimension they scale with (often
  `n_states = 2 * n_sections`, `n_inputs = n_sections` — derive them, do not
  guess),
- numeric **ranges** (`3 <= horizon <= 30`, strictly positive weights, finite),
- required **duration or sample count** (a log "spanning at least T seconds"
  must satisfy `time[-1] - time[0] >= T`, so sample count and `dt` both matter),
- any **ordering convention** that is a contract downstream (state ordering,
  reference layout).

Then make the runner print a short table of what it wrote: file, number of
entries, time span, key metrics. A run that does not print that table has not
been verified.

## Self-consistency: the files must agree with each other

Evaluators and reviewers check invariants across files. Build them in, do not
hope:

- **Design file**: `A`, `B`, `Q`, `R`, `K` must describe *one* LQR/MPC problem.
  Solve the Riccati equation again from the emitted `A, B, Q, R` and compare to
  the emitted `K`; require relative agreement (see `finite-horizon-lqr`, whose
  `lqr_consistency_error` does exactly this). A mismatch almost always means a
  coordinate-scaling error, not a solver quirk.
- **Stability**: `max|eig(A - B K)| < 1`. Assert it in the runner.
- **Log**: every entry has the same state/input dimensions; `references` has
  the *full* state length (tensions **and** velocities), not just the tracked
  subset; time strictly increases; the span meets the requirement.
- **Metrics**: recompute them from the log you ship, not from an earlier run and
  not by hand. If you edit any file, re-run the validator.
- **Safety bounds**: check the shipped log against the plant's declared safe
  limits (maximum/minimum tension, actuator limits, velocity sanity). A log whose
  mean error is good but which exceeded a hard bound once is a failed run.

## Validate with a command, not with a glance

`scripts/validate_artifacts.py` collects schema, log, target and LQR-consistency
checks into one pass/fail report. Instantiate the spec from the task's own
statement:

```python
import json, numpy as np
from validate_artifacts import (Checker, check_contains, check_scalar,
                                check_vector, check_matrix, check_timeseries,
                                check_targets, check_lqr_bundle, load_json)

# Transcribe these from the task statement once, at the start.
REQ = {
    "horizon_range": (H_MIN, H_MAX),
    "min_span": T_REQUIRED,
    "targets": {"steady_state_error": (SSE_MAX, "lt"),
                "settling_time": (TS_MAX, "lt"),
                "max_tension": (T_MAX, "lt"),
                "min_tension": (T_MIN, "gt")},
}

cfg = json.load(open(CONFIG_PATH))       # the task's own config file
n = cfg["num_sections"]                  # read the dimensions, never hardcode them
nx, nu = 2 * n, n

c = Checker()
params = load_json("controller_params.json")
check_contains(c, "params keys", params,
               ["horizon_N", "Q_diag", "R_diag", "K_lqr", "A_matrix", "B_matrix"])
check_scalar(c, "horizon", params["horizon_N"],
             lo=REQ["horizon_range"][0], hi=REQ["horizon_range"][1], integer=True)
check_vector(c, "Q_diag", params["Q_diag"], nx, positive=True)
check_vector(c, "R_diag", params["R_diag"], nu, positive=True)
check_matrix(c, "K_lqr", params["K_lqr"], (nu, nx))
check_matrix(c, "A_matrix", params["A_matrix"], (nx, nx))
check_matrix(c, "B_matrix", params["B_matrix"], (nx, nu))
check_lqr_bundle(c, "params", params["A_matrix"], params["B_matrix"],
                 np.diag(params["Q_diag"]), np.diag(params["R_diag"]),
                 params["K_lqr"])

log = load_json("control_log.json")
check_contains(c, "log keys", log, ["phase", "data"])
c.add("log phase", log["phase"] == "control", repr(log.get("phase")))
check_timeseries(c, "log data", log["data"],
                 item_keys={"tensions": "vector", "velocities": "vector",
                            "control_inputs": "vector", "references": "vector"},
                 lengths={"tensions": n, "velocities": n,
                          "control_inputs": nu, "references": nx},
                 min_span=REQ["min_span"])

metrics = load_json("metrics.json")
check_targets(c, "metrics", metrics, REQ["targets"])
c.assert_ok()
```

Fill `REQ` from the task statement — ranges, target bounds (and whether each is a
`lt` or `gt`), and the required log duration. Do not copy a previous task's
numbers; the validator's job is to check *your* contract.

Two habits worth keeping:

- Run the validator **before** tuning anything further, and again at the end.
- Keep the runner idempotent: running it overwrites all required files. Then
  "is the deliverable current?" is answered by re-running one command.

## Timeboxing exploratory work

The failure mode is not laziness; it is an unbounded investigation of a real
phenomenon (noise, conditioning, a solver that stalls) that consumes the whole
session. Guards:

- **Bound every exploratory command** with a wall-clock timeout and a small
  parameter grid (`timeout 120 python3 sweep.py`, a handful of points per
  axis). An unbounded grid plus a slow solver is how a terminal session dies
  mid-run and takes the untested artifact with it.
- **Time one call before sweeping.** Solve the Riccati equation (or any other
  expensive step) once, print the elapsed time, and only then decide how many
  configurations you can afford.
- **One change, one re-run, one regenerated artifact set.**
- **Stop when the measured quantity is comfortably inside the requirement.**
  A diagnostic that is interesting but does not move a pass/fail number is work
  for after the deliverables are safely on disk — usually after the session.
- If a target still fails at the end, ship the best valid set with honest
  metrics rather than an invalid set with a better design.

## Close-out checklist

1. Re-run the single runner command from a clean shell.
2. Run the validator; every check PASS.
3. `ls -l` the required files; `python3 -c "import json; json.load(open(...))"`
   each one (a truncated write is a real failure mode).
4. Print the final metrics next to the targets.
5. Only then stop editing.

## Common mistakes

- Writing artifacts into a scratch directory, or under a different name, and
  copying them "later".
- Hand-writing the metrics file from numbers seen in a terminal instead of
  computing it from the shipped log.
- Emitting only the tracked subset in `references` when the contract asks for the
  full state.
- Shipping a log shorter than the required span because the interesting part
  finished earlier — extend the run, do not shorten the requirement.
- Editing `A`/`B` "to match the plant better" without re-solving for `K`, so the
  design file stops being one consistent problem.
- Modifying a file the task forbids modifying, instead of importing it
  read-only.
- Leaving the last run as a diagnostic that printed numbers but wrote no files.
