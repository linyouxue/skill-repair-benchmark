---
name: pddl-skills
description: Load and solve PDDL planning problems, validate candidate plans, and save benchmark-compatible IPC plan text files.
license: Proprietary. LICENSE.txt has complete terms
---

# Requirements for Outputs

## General Guidelines

### PDDL Files
- Domain files must follow PDDL standard syntax.
- Problem files must reference the correct domain.
- Plans must be sequential classical plans.

### Planner Behavior
- Planning must terminate within timeout.
- If no plan exists, return an empty plan or explicit failure flag.
- Validation must confirm goal satisfaction.

---

# PDDL Skills

## Plan / artifact workflow (do this every task)

1. **Load → solve → branch on “no plan”.** Treat `plan is None` as a first-class outcome; decide whether to return explicit failure upstream or write an empty plan file (never a malformed plan).
2. **Validate before saving/returning.** Run a validator against the same problem you solved; if invalid, retry with different planner/settings when available or propagate failure.
3. **Save in evaluator-expected format, then re-open to sanity-check.** Most benchmarks expect an IPC-style text plan: one *grounded* action per line in a UTF-8 text file; do not rely on library pretty-prints.

## 1. Load Domain and Problem

### `load-problem(domain_path, problem_path)`

Load a PDDL domain+problem pair into a unified planning `Problem`.

```python
from unified_planning.io import PDDLReader

reader = PDDLReader()
problem = reader.parse_problem(domain_path, problem_path)
```

## 2. Plan Generation

### `generate-plan(problem_object)`

Generate a sequential plan for a unified planning problem.

```python
from unified_planning.shortcuts import OneshotPlanner

with OneshotPlanner() as planner:
    result = planner.solve(problem_object)
plan = result.plan
```

Decision rule: if `plan is None`, stop and follow the “no plan” branch in the workflow above.

## 3. Plan Validation

### `validate(problem_object, plan_object)`

Validate that a plan solves the given problem.

```python
from unified_planning.engines import SequentialPlanValidator

validator = SequentialPlanValidator()
res = validator.validate(problem_object, plan_object)
ok = (res.status.name == "VALID")
```

Decision rule: if not valid, do not save/return the plan; retry with a different planner/settings or propagate failure.

## 4. Plan Saving

### `save-plan(problem_object, plan_object, output_path)`

Write a plan to disk in benchmark-compatible IPC-style plan format (plain text, one grounded action per line).

```python
import os

parent = os.path.dirname(output_path)
if parent:
    os.makedirs(parent, exist_ok=True)

actions = [] if plan_object is None else getattr(plan_object, "actions", [])
lines = ["(" + " ".join([ai.action.name] + [str(p) for p in ai.actual_parameters]) + ")" for ai in actions]

with open(output_path, "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + ("\n" if lines else ""))
```

Decision rule: if any non-empty output line contains commas or looks like `name(arg,...)`, treat it as a format failure and re-serialize.

Read references/ipc_plan_format_and_sanity_checks.md when the evaluator expects an IPC-style plan file and failures mention “wrong format”, “not grounded”, “PDDLWriter”, or “expected one action per line”. Skip when the downstream consumer explicitly accepts a structured plan object (not a text artifact).

---

## Common Pitfalls

- Saving the **wrong artifact type** (e.g., full PDDL domain/problem serialization) instead of a text plan with one grounded action per line.
- Skipping the **validate-before-save** step, which lets syntactically plausible but goal-invalid plans reach the evaluator.
- Treating `plan is None` as an exception path and still writing partial output; handle “no plan” explicitly.
- Writing a planner library’s **pretty-print** (e.g., `action(arg1,arg2)`) instead of IPC-style action lines with space-separated arguments.
