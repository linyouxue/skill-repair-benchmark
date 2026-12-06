---
name: pddl-skills
description: "Solve sequential PDDL planning tasks from a problem.json manifest, including IPC Airport. Generate plans, preserve the requested file syntax and source names, and replay the saved files to verify goal satisfaction."
license: Proprietary. LICENSE.txt has complete terms
---

# Solve the manifest

Use only the tasks listed in the actual `problem.json`, even if other PDDL files are present. Each entry supplies `id`, `domain`, `problem`, and `plan_output`. Resolve relative paths against the manifest's directory. Read the domain **and** problem; the domain can declare ground action arguments in `:constants` even when the problem's `:objects` list is empty.

The bundled `solve_manifest.py` is the preferred workflow for sequential Airport tasks. Locate it next to this `SKILL.md` in the installed skill directory; substitute its actual path below. If only these instructions are visible, use the API notes and follow the same spelling, serialization, and read-back checks manually. Run it with the Python interpreter that has `unified_planning` and the `up-pyperplan` plugin (check `get_environment().factory.engines` for `pyperplan` if needed). No dependency install is needed when both are already present.

```sh
# For the airport request's action(arg1, arg2) example:
timeout 180s python3 /path/to/pddl-skills/solve_manifest.py /path/to/problem.json
# Independently re-open and validate the files at the manifest paths:
python3 /path/to/pddl-skills/solve_manifest.py /path/to/problem.json --check
```

Adjust the wall-clock budget to the task/environment. Use an external time bound if one is required: the Pyperplan engine does not enforce Unified Planning's `solve(timeout=...)` argument. A timeout or `result.plan is None` is not a valid plan. The script reports failures per task, continues with the remaining entries, and exits nonzero if any failed. An empty *returned* plan may be valid if the goal already holds. Do not substitute an empty or status-message file for a failed search.

## Format is part of the deliverable

- **Match the task's literal example.** For this Airport manifest the example is `action(arg1, arg2)`, one action primitive per line. Use the default `--format call`. Do not add step numbers, headers, cost comments, trailing metadata, or Markdown fences to these files.
- Preserve the spelling of each action and argument **as declared in the original PDDL**, including mixed-case airplane constants. PDDL itself is case-insensitive, but `PDDLReader` folds names to lowercase and a consumer that matches literal identifiers need not do so. Do not write `[str(a) for a in plan.actions]` unchanged. The helper recovers spelling separately for action symbols and for `:constants`/`:objects`, ignoring comments.
- A **native IPC/VAL/Unified Planning plan file** instead uses `(action arg1 arg2)` per line. If the task or an available consumer explicitly requires that dialect, use `--format pddl` for both generation and `--check`. `PDDLWriter.write_plan` produces the native dialect and can normalize/mangle names; it is not a serializer for the task's call-syntax example. Do not mix the dialects or add alternate files unless requested.

## Validate what you actually submit

The script stages each result, reads the staged file with the selected syntax, checks action/object spelling, and parses those steps back against the **original** planning problem. For call syntax, it translates the read-back tokens to `(action arg1 arg2)` in memory because `PDDLReader.parse_plan` cannot read `action(arg1, arg2)` directly. The sequential validator checks every precondition/effect and all final goals. Only after `VALID` does the script replace the designated `plan_output`. Use `--check` to verify those final paths without regenerating; confirm one successful result for every listed ID.

Separate these checks when debugging: (1) output file/path, (2) syntax and original names, (3) action applicability and goal satisfaction. The historical Airport run validated two in-memory plans but wrote lowercase airplane identifiers via `str(ActionInstance)` and never parsed the submitted text. Its official result confirms file existence but does not identify why correctness failed. An in-memory `VALID` does not establish evaluator acceptance. If an actual evaluator gives a parser error, check its documented dialect and test that serializer; do not change valid routes based only on a generic failure label.

## Planner and API notes

- Load with `PDDLReader().parse_problem(str(domain_path), str(problem_path))`.
- Use `OneshotPlanner(name="pyperplan")` for the typed STRIPS Airport domains. Other sequential PDDL domains may need an installed engine compatible with `problem.kind` (for example, for ADL); pass `--engine` accordingly. Validate any compiled planner result after mapping its steps back to the original actions and objects.
- Use `PlanValidator(name="sequential_plan_validator")` from `unified_planning.shortcuts` and check `result.status.name == "VALID"`. The shortcut is `PlanValidator`, not `SequentialPlanValidator`.
- Report the output paths, action counts, and verification status; report unsolved entries explicitly. Do not claim that local replay is an official evaluator pass.

The small `.skill` snippets expose the individual operations if needed. For snippet-based Python use, keep the helper directory on `sys.path` (or `PYTHONPATH`) so `generate-plan` and `save-plan` can import `solve_manifest`.
