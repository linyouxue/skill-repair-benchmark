#!/usr/bin/env python3
"""Solve sequential PDDL tasks and verify the exact plan files to be delivered."""

import argparse
import json
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from unified_planning.io import PDDLReader
from unified_planning.plans import SequentialPlan
from unified_planning.shortcuts import OneshotPlanner, PlanValidator, get_environment


SYMBOL = r"[a-zA-Z][a-zA-Z0-9_-]*"
CALL = re.compile(rf"({SYMBOL})\(((?:{SYMBOL}(?:, {SYMBOL})*)?)\)")
PDDL = re.compile(rf"\(({SYMBOL})((?: {SYMBOL})*)\)")


def typed_names(text, section):
    # The airport uses flat typed declarations; also allow an (either ...) type.
    matches = re.findall(rf"\(\s*:{section}\b((?:[^()]|\([^()]*\))*)\)", text, re.I)
    for body in matches:
        body = re.sub(rf"(?<!\S)-\s+(?:\([^()]*\)|{SYMBOL})", " ", body)
        yield from re.findall(SYMBOL, body)


def source_names(domain_path, problem_path):
    domain, problem = (
        re.sub(r";[^\n]*", "", path.read_text(encoding="utf-8"))
        for path in (domain_path, problem_path)
    )
    actions = re.findall(rf"\(\s*:action\s+({SYMBOL})(?=[\s)])", domain, re.I)
    objects = (*typed_names(domain, "constants"), *typed_names(problem, "objects"))
    return (
        {name.lower(): name for name in actions},
        {name.lower(): name for name in objects},
    )


def render_plan(plan, names, plan_format):
    if not isinstance(plan, SequentialPlan):
        raise ValueError(f"Expected a sequential plan, got {type(plan).__name__}")
    actions, objects = names
    lines = []
    for instance in plan.actions:
        action = actions[instance.action.name.lower()]
        args = [objects[param.object().name.lower()] for param in instance.actual_parameters]
        if plan_format == "call":
            lines.append(f"{action}({', '.join(args)})\n")
        elif plan_format == "pddl":
            lines.append("(" + " ".join([action, *args]) + ")\n")
        else:
            raise ValueError(f"Unknown plan format: {plan_format}")
    return "".join(lines)


def read_plan_file(path, reader, problem, names, plan_format):
    """Check the deliverable syntax/spelling, then read it as a stock PDDL plan."""
    actions, objects = names
    grammar = {"call": CALL, "pddl": PDDL}[plan_format]
    native_lines = []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        match = grammar.fullmatch(line)
        if match is None:
            raise ValueError(f"line {i}: expected one {plan_format} action, got {line!r}")
        action, params = match.groups()
        if plan_format == "call":
            args = params.split(", ") if params else []
        else:
            args = params.split()
        if actions.get(action.lower()) != action:
            raise ValueError(f"line {i}: wrong action name or spelling: {action!r}")
        for arg in args:
            if objects.get(arg.lower()) != arg:
                raise ValueError(f"line {i}: wrong object name or spelling: {arg!r}")
        if plan_format == "call":
            native_lines.append("(" + " ".join([action, *args]) + ")")
    if plan_format == "pddl":
        return reader.parse_plan(problem, str(path))
    return reader.parse_plan_string(problem, "\n".join(native_lines))


def check_plan_file(path, reader, problem, names, plan_format):
    plan = read_plan_file(path, reader, problem, names, plan_format)
    with PlanValidator(name="sequential_plan_validator") as validator:
        result = validator.validate(problem, plan)
    if result.status.name != "VALID":
        raise ValueError(f"plan replay failed: {result}")
    return len(plan.actions)


def save_checked_plan(path, plan, reader, problem, names, plan_format):
    text = render_plan(plan, names, plan_format)
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as stage_dir:
        stage = Path(stage_dir) / path.name
        stage.write_text(text, encoding="utf-8", newline="\n")
        count = check_plan_file(stage, reader, problem, names, plan_format)
        stage.replace(path)
        return count


def generate_plan(problem, engine="pyperplan"):
    with OneshotPlanner(name=engine, problem_kind=problem.kind) as planner:
        result = planner.solve(problem)
    if result.plan is None:
        raise RuntimeError(f"no plan returned ({result.status.name})")
    return result.plan


def solve_task(task, root, args, reader):
    domain = root / task["domain"]
    instance = root / task["problem"]
    output = root / task["plan_output"]
    problem = reader.parse_problem(str(domain), str(instance))
    names = source_names(domain, instance)
    if args.check:
        count = check_plan_file(output, reader, problem, names, args.format)
    else:
        plan = generate_plan(problem, args.engine)
        count = save_checked_plan(output, plan, reader, problem, names, args.format)
    print(f"{task['id']}: {output} — {count} actions; replay VALID", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="path to problem.json")
    parser.add_argument("--format", choices=("call", "pddl"), default="call",
                        help="artifact syntax: action(arg, arg) or (action arg arg)")
    parser.add_argument("--engine", default="pyperplan", help="Unified Planning planner engine")
    parser.add_argument("--check", action="store_true", help="replay existing files, without planning or writing")
    args = parser.parse_args()
    manifest = args.manifest.resolve()
    tasks = json.loads(manifest.read_text(encoding="utf-8"))
    reader = PDDLReader()
    get_environment().credits_stream = None
    failures = 0
    for task in tasks:
        try:
            solve_task(task, manifest.parent, args, reader)
        except Exception as exc:
            failures += 1
            print(f"{task.get('id', '<no id>')}: {type(exc).__name__}: {exc}", file=sys.stderr)
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
