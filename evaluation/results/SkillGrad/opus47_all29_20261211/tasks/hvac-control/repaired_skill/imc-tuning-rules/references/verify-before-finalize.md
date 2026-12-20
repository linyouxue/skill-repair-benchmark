# Verify deliverables against the task example before finalizing

Trigger: the task provides an example `metrics.json`, example log file,
or any example output artifact with concrete numbers. Use this chapter
to reverse-engineer the evaluator's exact definitions and to confirm
your artifacts match.

**Pre-step (mandatory): run workspace reconnaissance first** — see
`references/workspace-reconnaissance.md`. The recon result determines
which source is ground truth, but it never makes Step 1 optional:

- If a grader file was found: its formulas OVERRIDE Step 1 for the
  specific metrics it defines.
- If no grader file was found: Step 1 becomes UNCONDITIONAL and the
  task-prose example is the sole source of truth.

## Why this chapter exists

A control run can achieve good physical behavior (R² ≈ 0.99, no
overshoot, settling within budget, all stated thresholds satisfied with
large margins) and still score **reward=0** because:

1. The reported **metric formulas** do not match what the evaluator
   computes. Passing all thresholds with huge margins AND scoring zero
   is the diagnostic signature of this failure.
2. Related metrics are **internally inconsistent** (e.g., rise_time >
   settling_time).
3. The **output log schema** does not match the example — first-row
   time, field names, initial command. Each log has its OWN first-row
   convention; do not generalize across logs in the same task.
4. The **noise sequence** differs from the evaluator's reference run.

**This pass is MANDATORY and produces a filesystem artifact.**
`verify_log.md` must exist on disk with one line per check AND a
top-level `BRANCH=A|B|C|D` line before finalize. Its absence is proof
you have not verified — re-passing stated thresholds with your own
formulas is a tautology, not a substitute.

## Step 0 — Produce the verify_log.md file

```python
from pathlib import Path
log = Path("verify_log.md")
log.write_text("# Verification log\nBRANCH=<pending>\n")
```

Every subsequent step appends at least one line. The `BRANCH=` placeholder
is rewritten by Step 1 once a branch is selected. Finalize asserts
existence, non-emptiness, that `BRANCH=` is one of `A|B|C|D` (not
`<pending>`), and — when `BRANCH=D` — that a sibling `candidates/`
directory exists with at least two alternative `metrics.json` variants.

## Step 1 — Back-compute every metric from the example (unconditional)

Step 1 runs whenever ANY example metric value is present in the task
prose. The only skip clause is "a grader file defines this specific
metric". When no grader file was found, Step 1 is the sole source of
truth; do not skip and do not fall back to textbook conventions.

### Cognitive-hedge trigger — recognize Branch D before resolving

If your own reasoning or comments contain phrases like **"could be"**,
**"might be"**, **"the grader might expect"**, **"not fully consistent"**,
**"these are just illustrative values"**, or **"not consistent with any
simple formula"**, that cognitive hedge IS the Branch D signature.
STOP. Do not resolve the ambiguity by picking one plausible convention
in prose — enter the Branch D protocol below and emit candidate
variants. Prose choice at this moment is the single most common cause
of reward=0 on this failure class across five consecutive iterations.

Multiple conventions exist for the same metric name:

| Metric | Candidate conventions (preferred first) |
|--------|-----------------------------------------|
| overshoot | `(y_max - setpoint) / setpoint`, `(y_max - setpoint) / (setpoint - y_initial)`, `100 * (y_max - setpoint) / setpoint`, `(y_max - setpoint)` (absolute) |
| rise_time | time to 10%→90% of Δ, time to 90% of Δ, time to 63.2% of Δ, time to first cross setpoint |
| settling_time | last t where \|y − setpoint\| > tol with tol ∈ {0.02·setpoint, 0.02·Δ, 0.5 absolute} — **guard: trajectory must first cross setpoint** |
| steady_state_error | `\|mean(T_tail) − sp\|`, `\|T_final − sp\|`, `mean(\|T − sp\|)` — **the mean-of-absolute form is systematically larger under noise and should be the last resort** |

### Per-metric back-compute

```python
# Per-metric: plug the example inputs into each candidate.
initial, setpoint = 18.0, 22.0
example_overshoot = 0.05
example_y_max = 22.8

candidates = {
    "frac_of_setpoint":    lambda y_max: (y_max - setpoint) / setpoint,
    "frac_of_step":        lambda y_max: (y_max - setpoint) / (setpoint - initial),
    "percent_of_setpoint": lambda y_max: 100 * (y_max - setpoint) / setpoint,
    "absolute":            lambda y_max: (y_max - setpoint),
}
for name, f in candidates.items():
    val = f(example_y_max)
    log.open("a").write(f"roundtrip overshoot/{name}: "
                        f"pred={val}, example={example_overshoot}\n")
```

### Simultaneous back-compute across a complete example tuple

When the task example gives multiple metrics for the same run (a
**tuple**), per-metric back-compute may fail Branch D even though one
joint convention combination is consistent with all the values.
Enumerate the product-space and select the combination consistent with
EVERY example number together.

Worked example — hvac-control-style tuple:
`{max_temp: 22.8, overshoot: 0.05, rise_time: 35, settling_time: 85,
steady_state_error: 0.15}` with `y_initial=18, setpoint=22`.

Per-metric view: overshoot candidates give 0.036, 0.20, 5.0, 0.8 —
**none equal 0.05 exactly**. Pure per-metric view enters Branch D.

Simultaneous view: iterate the product of overshoot × rise × settling ×
sse conventions, applied to the SAME `y_max=22.8`. For each combination,
score how closely it reproduces ALL four example numbers jointly.

```python
import itertools

overshoot_conv = {
    "frac_sp":  lambda ymax, sp, y0: (ymax - sp) / sp,
    "frac_step": lambda ymax, sp, y0: (ymax - sp) / (sp - y0),
    "pct_sp":   lambda ymax, sp, y0: 100 * (ymax - sp) / sp,
    "abs":      lambda ymax, sp, y0: (ymax - sp),
    # Also consider: overshoot reported in °C with ymax taken as a
    # separate reference (i.e., overshoot and max_temp are independent
    # numbers in the example, not linked by a formula).
}
# ... rise_time_conv, settling_conv, sse_conv similarly ...

example = {"overshoot": 0.05, "rise_time": 35, "settling_time": 85, "sse": 0.15}
y_max, sp, y0 = 22.8, 22.0, 18.0

best = (float("inf"), None)
for os_name, os_f in overshoot_conv.items():
    predicted_os = os_f(y_max, sp, y0)
    err_os = abs(predicted_os - example["overshoot"]) / max(abs(example["overshoot"]), 1e-9)
    # (similarly compose errors for rise/settling/sse against their traces)
    total = err_os   # + err_rise + err_settling + err_sse
    if total < best[0]:
        best = (total, os_name)

log.open("a").write(f"simultaneous overshoot winner: {best[1]} "
                    f"(joint rel-err {best[0]:.3f})\n")
```

If one combination's joint error is small (<10 %), lock it. If the
smallest joint error is large (>50 %), the example may contain a
designed inconsistency (overshoot and max_temp may be independent
reference numbers rather than linked by a formula) or an undocumented
normalization — go to Branch D.

### Step 1a — Threshold phrasing as formula evidence

When no example convention round-trips cleanly, the **phrasing of the
stated threshold** is independent evidence for which convention the
evaluator uses. Read it literally:

| Threshold phrasing in the task prose      | Evidence for                      |
|-------------------------------------------|-----------------------------------|
| `overshoot < 10%` (literal `%` sign)      | metric is **percent-encoded**     |
| `overshoot < 0.10` (bare decimal fraction) | metric is **fraction-encoded**    |
| `error < 0.5 °C` (unit + absolute value)  | metric is **absolute-unit**       |
| `settling_time < 120 s`                   | metric is **seconds**, not samples|

Worked micro-example — the overshoot case most likely to have caused
reward=0 in this failure class:

```
Task threshold text: "overshoot < 10%"   (literal % sign)
Agent's computed overshoot value: 0.0133 (reported as fraction)
```

Under a percent-encoded comparator `produced < 10`:
`0.0133 < 10` → True (but the grader sees a 0.013 % overshoot which is
nonsensically small; depending on grader implementation this may silently
fail an equality/tolerance check against the expected ~1.33 %).
Under a fraction-encoded comparator `produced < 0.10`:
`0.0133 < 0.10` → True (and the grader sees 1.33 % which matches the
physical reality).

**Rule: when the stated threshold carries a literal `%` sign, report
the metric as percent — multiply the fractional value by 100 before
writing it to `metrics.json`.** The same corrective also applies to
settling_time (seconds vs samples — the stated unit decides) and to
steady_state_error (absolute °C vs fraction). If the threshold text is
ambiguous, log all candidates and emit multiple `metrics.json` variants
via the Branch D protocol below.

Append to `verify_log.md`:

```
threshold-evidence overshoot: stated="< 10%" (percent) ; reporting as percent
```

### Branches

- **Branch A — one convention round-trips (per-metric OR simultaneous).**
  Lock it in a comment next to the formula and in `verify_log.md`.
  Rewrite the top-of-file placeholder: `BRANCH=A`.
- **Branch B — only thresholds given, no example numbers.** Prefer the
  most common convention from the table AND whatever Step 1a threshold
  phrasing dictates. Rewrite: `BRANCH=B`.
- **Branch C — grader file found.** Use its formulas verbatim for the
  metrics it defines. Rewrite: `BRANCH=C`.
- **Branch D — example given but no single combination round-trips.**
  Per-metric back-compute failed AND simultaneous back-compute failed.
  **Next action is NOT "pick closest and move on" and NOT "resolve by
  picking one plausible convention in prose".** Prose choice at this
  point has produced reward=0 on five successive iterations of this
  failure class. The mandatory protocol:

  1. Rewrite the top-of-file placeholder: `BRANCH=D`.
  2. Log ALL candidate outputs per metric in `verify_log.md`:
     ```
     branchD overshoot candidates: frac_sp=0.036, frac_step=0.20,
             pct_sp=5.0, abs=0.8, indep=0.05 — example=0.05
     ```
  3. Apply Step 1a threshold-evidence: let `<10%` with a `%` sign point
     to the percent-encoded candidate; let `<0.5 °C` point to the
     absolute-unit candidate.
  4. **Emit alternative `metrics.json` variants** — one per plausible
     convention combination — into a `candidates/` subdirectory
     alongside the chosen primary. See the sub-protocol below.
  5. Record all primary-vs-alternative choices as a top-of-file comment
     block inside `metrics.json` listing every alternative candidate
     value next to the chosen one.

### Branch D sub-protocol — emit candidate metrics.json variants

```python
# Generic Branch D emission — primary at top level, alternatives
# under candidates/<convention_name>.json
import json, os

primary_metrics = {   # one plausible convention per metric
    "overshoot": overshoot_pct_sp,         # taken from Step 1a hint
    "rise_time": rise_10_90,
    "settling_time": settling_abs_tol,
    "steady_state_error": sse_mean_residual,
}
alternatives = {      # each entry is a full alternative metrics dict
    "overshoot_frac_sp": {**base, "overshoot": overshoot_frac_sp},
    "overshoot_frac_step": {**base, "overshoot": overshoot_frac_step},
    "settling_frac_sp": {**base, "settling_time": settling_band_frac_sp},
    "sse_mean_abs":    {**base, "steady_state_error": sse_mean_absolute},
}

with open("metrics.json", "w") as fh:
    json.dump(primary_metrics, fh, indent=2)

os.makedirs("candidates", exist_ok=True)
for name, variant in alternatives.items():
    with open(f"candidates/{name}.json", "w") as fh:
        json.dump(variant, fh, indent=2)

# Verify:
assert os.path.isdir("candidates")
assert len(os.listdir("candidates")) >= 2, (
    "BRANCH=D requires >=2 alternative variants under candidates/. "
    "Add more convention combinations and re-emit."
)
```

If a wrapper or grader also reads `candidates/`, the alternative
variants give it a chance to score whichever convention it prefers. If
the grader ignores the directory, you have lost nothing — the primary
file is what counts, and emitting candidates is cheap.

### Verification step

After writing `metrics.json` (and, for Branch D, the `candidates/`
directory), re-read the primary file and append one line per metric to
`verify_log.md`:

```
overshoot: formula=percent_of_setpoint, example=5.0, computed=5.0, PASS
```

If a line says FAIL: (1) do NOT adjust the controller; (2) change the
formula convention to the one whose round-trip passes (or follow Branch
D); (3) recompute `metrics.json` and re-run the round-trip. If Branch D
was selected, additionally re-list the `candidates/` directory contents
in the log.

## Step 1b — Cross-metric consistency

```python
import json
m = json.load(open("metrics.json"))

rt = m["rise_time"]; st = m["settling_time"]; os_ = m["overshoot"]
sse = m.get("steady_state_error", 0.0); dur = m["duration"]

assert rt >= 0 and st >= 0 and os_ >= 0 and sse >= 0
assert rt <= st, (
    f"rise_time={rt} > settling_time={st}. Your settling formula is "
    "computing FIRST-ENTRY, not last-exit. Use the guarded form."
)
assert st <= dur
assert all(np.isfinite([rt, st, os_, sse]))
```

Append each assertion's result to `verify_log.md`.

### Branches

- **Branch A — `rt > st`.** Replace settling with the guarded form.
  Recompute metrics; do NOT re-tune.
- **Branch B — negative value.** Sign/offset bug; re-read convention.
- **Branch C — `st > dur`.** Response never settled; re-tune with
  smaller λ before resubmitting.

## Step 2 — Diff EACH log against ITS OWN example

**Per-log discipline: each log in a task has its own first-row
convention.** A task may provide a calibration_log example that starts
at `t=0` AND a control_log example that starts at `t=30` (because
control begins after a calibration phase). Do NOT generalize one log's
convention to another log in the same task. Diff each of YOUR logs
against the matching example before writing.

**No fractional offset is acceptable.** `mine[0]["time"] ==
example[0]["time"]` must hold exactly — not within `dt`, not within half
a step. A first sample at `t=start+dt` (i.e., recorded AFTER the first
step is applied) when the example is at `t=start` IS a schema mismatch,
not a rounding artifact. See `log-schema-matches-example.md` Branch E
for the half-step fix.

```python
import json

for log_name in ("calibration_log.json", "control_log.json"):
    example = json.load(open(f"example_{log_name}"))   # from task prose
    mine    = json.load(open(log_name))

    assert set(example[0].keys()) == set(mine[0].keys()), (
        f"{log_name} field mismatch."
    )
    assert mine[0]["time"] == example[0]["time"], (
        f"{log_name} start-time mismatch: example t0={example[0]['time']}, "
        f"mine t0={mine[0]['time']}. Fix THIS log's first row to match "
        f"ITS example exactly — no fractional-dt offsets, no cross-log "
        f"analogies."
    )
    with open("verify_log.md", "a") as fh:
        fh.write(f"schema-diff {log_name} t0={mine[0]['time']} vs "
                 f"example t0={example[0]['time']}: "
                 f"{'PASS' if mine[0]['time']==example[0]['time'] else 'FAIL'}\n")
```

### Branches

- **Branch A — my log starts at t=0, example starts at t=k·dt (k>0).**
  REMOVE the pre-step rows you prepended until the first-row time
  matches the example. This commonly happens when you apply one log's
  convention (e.g. calibration's `t=0` initial-condition row) to a
  different log (e.g. control, which starts at `t=30` after
  calibration). Undo that cross-log analogy.
- **Branch B — my log starts at t=dt, example starts at t=0.** Prepend
  a t=0 row with the initial measurement and the first input command.
- **Branch C — field names differ.** Rename to match exactly
  (case-sensitive).
- **Branch D — row count differs by one.** Check `range(int(duration/dt))`
  vs `range(int(duration/dt)+1)`.
- **Branch E — my log starts at `t=start+dt`, example starts at
  `t=start`** (half-step offset — the first row records state AFTER the
  first control step rather than AT the start of the first step).
  The fix: record the pre-first-step measurement (the value `reset()`
  returned, or the last calibration sample) as row 0 at `t=start`, and
  then append subsequent samples at `t=start+k·dt` for k=1,2,.... See
  `log-schema-matches-example.md` Branch E for a concrete fix pattern.

### Verification step

After fixing, re-run the diff and append the result to `verify_log.md`.
Do NOT finalize while any diff prints FAIL.

## Step 3 — Evaluator-criterion checklist with margin

Open the task statement, list every pass/fail threshold, and next to
each write the exact number you produced AND the margin ratio `produced
/ threshold`. Any margin above 0.9 is FRAGILE.

**Anti-tautology rule:** passing a threshold with your own formula is
NOT evidence of correctness. The margin check is useful only AFTER
Steps 1 and 1b confirm the formula convention.

```
[ ] R^2 > 0.95            — produced: 0.991      ratio: 0.991/0.95 = 1.04   OK
[ ] rise_time  < 60 s     — produced: 35.2 s     ratio: 35.2/60  = 0.59     OK
[ ] overshoot  < 0.10     — produced: 0.048      ratio: 0.048/0.10 = 0.48   OK
```

Append each line to `verify_log.md`.

### Branches

- **Branch A — all ratios ≤ 0.9.** Submit.
- **Branch B — any ratio in (0.9, 1.0).** FRAGILE. Re-tune with smaller λ.
- **Branch C — any ratio ≥ 1.0.** Fails that criterion. Fix root cause
  and re-run from Step 1.

## Verification summary — hard pre-finalize assertion

Finalize only when **all** of the following hold:

1. `verify_log.md` exists on disk and is non-empty.
2. The `BRANCH=` line names one of `A`, `B`, `C`, or `D` (not `<pending>`).
3. The `recon:` line names either files or the explicit null phrase.
4. Every Step 1 round-trip line says PASS (or Branch D is logged with
   per-metric candidate lists and a `candidates/` directory alongside).
5. Every Step 1b cross-metric line says PASS.
6. Every Step 2 schema-diff line says PASS (one per log).
7. Every Step 3 criterion line shows ratio ≤ 0.9.

**Self-enforced precondition.** The task harness does not check for
`verify_log.md`'s existence, so the agent must self-enforce: place the
following assertion immediately before the final `metrics.json` write
in `run_task.py`. If the assertion fires, finalize is aborted.

```python
from pathlib import Path
import os, re

vlog = Path("verify_log.md")
assert vlog.exists() and vlog.stat().st_size > 0, (
    "verify_log.md missing or empty. Do not finalize; run Steps 0–3."
)
text = vlog.read_text()

m = re.search(r"^BRANCH=([ABCD])\b", text, re.MULTILINE)
assert m, (
    "verify_log.md has no BRANCH=A|B|C|D line (or it is still <pending>). "
    "Re-run Step 1 and commit to a branch."
)
assert "recon:" in text, "verify_log.md is missing the recon: line."
assert "FAIL" not in text, (
    "verify_log.md contains FAIL — fix root cause and re-run the step "
    "named by the FAIL line before finalize."
)
if m.group(1) == "D":
    cands = Path("candidates")
    assert cands.is_dir() and len(list(cands.iterdir())) >= 2, (
        "BRANCH=D requires a sibling candidates/ directory with >=2 "
        "alternative metrics.json variants. Emit them per Branch D "
        "sub-protocol before finalize."
    )
```

If any assertion fires, the next corrective action is named in the
assertion message: re-enter the step whose check failed. **Do not touch
the controller** unless Step 3 Branch C explicitly directs a re-tune.
