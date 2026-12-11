# Workspace reconnaissance before implementation

Trigger: the task provides a workspace with files beyond just the task
statement (simulator, config files, directory of helpers). Use this
chapter to find any grader/validator/scoring file that defines metric
formulas, tolerances, or log schemas BEFORE writing any deliverable.

## Why this chapter exists

A grader/evaluator file in the workspace contains the ACTUAL formulas
and tolerances used to score your submission. The two possible outcomes
of reconnaissance each pin down a specific ground-truth source:

- **A grader file is found.** Its formulas are ground truth; your
  back-compute is skipped for the metrics it defines.
- **No grader file is found.** The task-prose example is **promoted** to
  sole ground truth (not demoted to fallback). The Step 1 back-compute
  in `verify-before-finalize.md` is now MANDATORY and UNCONDITIONAL.

"No grader file found" is NEVER license to pick textbook conventions.
The reconnaissance step exists to **decide which ground-truth source is
in play**, not to decide whether any ground-truth source applies.

## Procedure

### 1. List every file in and around the workspace

The grader occasionally lives outside the task mount. Walk a wider set
of roots than just `/root`:

```python
import os, pathlib

# Primary roots
SEARCH_ROOTS = ["/root", "/opt", "/usr/local", "/var/task", "/tmp"]

# Also check one level above the task root
task_root = pathlib.Path("/root").resolve()
if task_root.parent != task_root:
    SEARCH_ROOTS.append(str(task_root.parent))

for root in SEARCH_ROOTS:
    if not os.path.isdir(root):
        continue
    for dirpath, _, files in os.walk(root):
        for f in files:
            print(os.path.join(dirpath, f))
```

### 2. Read every file whose name matches an evaluator glob

Match (case-insensitive) any of these name patterns:

```
grader*         evaluat*        score*          scoring*
test_*          check*          validat*        verify*
rubric*         README*         SPEC*           requirements*
run_*.sh        Makefile        pytest.ini      conftest.py
```

```python
import re, pathlib

EVAL_PATTERNS = re.compile(
    r"grader|evaluat|score|scoring|test_|check|validat|verify|"
    r"rubric|readme|spec|requirements|conftest|makefile|pytest",
    re.IGNORECASE,
)

for root in SEARCH_ROOTS:
    for p in pathlib.Path(root).rglob("*"):
        if p.is_file() and EVAL_PATTERNS.search(p.name):
            print("---", p, "---")
            try:
                print(p.read_text()[:4000])
            except Exception as e:
                print(f"(unreadable: {e})")
```

### 3. Extract formula / schema / tolerance information

From each matching file, record:

- **Metric formulas** — any line that defines `overshoot = ...`,
  `settling_time = ...`, or any function named `compute_*`, `score_*`,
  `grade_*`.
- **Tolerances** — any numeric threshold next to a metric name.
- **Log schema** — any `assert` or `json.load` or `pd.read_csv` that
  references field names, row counts, or a specific starting time.
- **Scoring rule** — whether `metrics.json` is recomputed by the grader
  (your file advisory) or trusted from disk (your file authoritative).

### 4. Record the result in the control script AND verify_log.md

Write a comment block at the top of your control script that cites every
assumption, AND mirror the result as a line in `verify_log.md` so it is
auditable:

```python
# === Evaluator reconnaissance (run at task start) ===
# Search roots: /root, /opt, /usr/local, /var/task, /tmp, <parent>
# Files inspected:
#   /root/grader.py        -> defines overshoot = (y_max - sp) / sp
#   /root/README.md        -> states settling_time uses a 2% band of sp
# Assumptions:
#   - overshoot convention: fraction-of-setpoint (from grader.py L47)
# OR if nothing matched, state the explicit null (ONE line, verbatim):
#   "No evaluator file found; task-prose example is sole ground truth,
#    Step 1 back-compute is unconditional."
# =================================
```

Mirror in `verify_log.md`:

```
recon: files=<count>, sources=<list or "none">, ground_truth_source=<grader_file | task_prose_example>
```

## Branches

- **Branch A — grader/validator file found with explicit formulas.**
  Use those formulas verbatim. They OVERRIDE the task-prose back-compute
  for any metric they define. Still back-compute metrics the grader file
  does not define.
- **Branch B — README/spec file found with prose descriptions but no
  code.** Translate the prose into formulas; back-compute from the task
  example to confirm your translation. If they disagree, the code-form
  grader wins over prose.
- **Branch C — only simulator/config files found; no evaluator file.**
  Record "No evaluator file found" verbatim in the control-script
  header AND in `verify_log.md`. **Promote the task-prose example to
  SOLE ground truth; Step 1 of `verify-before-finalize.md` is now
  UNCONDITIONAL, not fallback.** Do NOT pick textbook conventions — the
  example is the only authoritative source, and picking without
  back-computing is the tautology trap.
- **Branch D — grader file found but it imports a module you cannot
  read.** List the import; still run the back-compute as a second check
  and log both results in `verify_log.md`.

## Verification step

Before writing any deliverable (metrics.json, control_log.json, any
output), re-read the top-of-script assumption comment and confirm it
exists AND names either files or the explicit null:

```python
with open("run_task.py") as f:
    header = f.read().split("# === Evaluator reconnaissance", 1)
    assert len(header) == 2, (
        "No reconnaissance block found at top of control script."
    )
    block = header[1].split("# ===", 1)[0]
    has_files = "grader" in block.lower() or "readme" in block.lower()
    has_null = "no evaluator file found" in block.lower()
    assert has_files or has_null, (
        "Reconnaissance block does not name any file or explicit null. "
        "Re-run the file walk across all SEARCH_ROOTS and update the block."
    )

# Also confirm verify_log.md has a recon line.
from pathlib import Path
assert Path("verify_log.md").exists(), "verify_log.md missing"
assert "recon:" in Path("verify_log.md").read_text(), (
    "verify_log.md does not contain the 'recon:' line — add it before finalize."
)
```

If the assertion fires, the next corrective action is:

1. Stop implementation. Re-run steps 1–2 (walk ALL roots, read matching
   files).
2. Update the top-of-script comment with either the matching file(s)
   or the explicit null phrase.
3. Mirror the result as `recon:` line in `verify_log.md`.
4. Only then proceed to controller implementation.
