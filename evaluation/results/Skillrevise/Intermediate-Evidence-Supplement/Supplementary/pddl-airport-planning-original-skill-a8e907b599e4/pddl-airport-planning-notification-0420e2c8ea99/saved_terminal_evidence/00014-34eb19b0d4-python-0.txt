import json, os, re
from pathlib import Path
from unified_planning.io import PDDLReader
from unified_planning.shortcuts import OneshotPlanner, get_environment
from unified_planning.engines import SequentialPlanValidator

get_environment().credits_stream=None

PROBLEM_JSON='/app/problem.json'
BASE=Path('/app')

AIRPLANE_RE=re.compile(r'\bairplane_[A-Za-z0-9_]+\b')

def airplane_case_map(domain_path: Path, problem_path: Path):
    txt=(domain_path.read_text('utf-8', errors='ignore')+'\n'+problem_path.read_text('utf-8', errors='ignore'))
    toks=sorted(set(AIRPLANE_RE.findall(txt)))
    # keep only tokens with uppercase (the ones we want to restore)
    return {t.lower(): t for t in toks if any(c.isupper() for c in t)}

def format_action(ai, case_map):
    params=[]
    for p in ai.actual_parameters:
        nm=p.object().name
        nm=case_map.get(nm.lower(), nm)
        params.append(nm)
    return f"{ai.action.name}({', '.join(params)})"

entries=json.loads(Path(PROBLEM_JSON).read_text('utf-8'))
reader=PDDLReader()
validator=SequentialPlanValidator()

for e in entries:
    domain_path=(BASE / e['domain']).resolve()
    problem_path=(BASE / e['problem']).resolve()
    out_path=(BASE / e['plan_output']).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    problem=reader.parse_problem(str(domain_path), str(problem_path))
    with OneshotPlanner(name='pyperplan') as planner:
        res=planner.solve(problem)
    if res.plan is None:
        raise SystemExit(f"No plan found for {e['id']}: {res.status}")

    valres=validator.validate(problem, res.plan)
    if str(valres.status) != 'ValidationResultStatus.VALID':
        raise SystemExit(f"Invalid plan for {e['id']}: {valres.status}")

    case_map=airplane_case_map(domain_path, problem_path)
    lines=[format_action(ai, case_map) for ai in res.plan.actions]
    out_path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f"{e['id']}: wrote {len(lines)} actions to {out_path}")
