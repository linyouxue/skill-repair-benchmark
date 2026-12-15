import json
import os
from unified_planning.io import PDDLReader
from unified_planning.shortcuts import OneshotPlanner, get_environment
from unified_planning.engines import SequentialPlanValidator

get_environment().credits_stream = None

with open('problem.json','r',encoding='utf-8') as f:
    tasks = json.load(f)

reader = PDDLReader()
validator = SequentialPlanValidator()

for t in tasks:
    domain = os.path.join('/app', t['domain']) if not os.path.isabs(t['domain']) else t['domain']
    prob = os.path.join('/app', t['problem']) if not os.path.isabs(t['problem']) else t['problem']
    out = os.path.join('/app', t['plan_output']) if not os.path.isabs(t['plan_output']) else t['plan_output']

    print(f"Solving {t['id']} ...")
    problem = reader.parse_problem(domain, prob)

    with OneshotPlanner(name='pyperplan') as planner:
        res = planner.solve(problem)

    if res.plan is None:
        raise RuntimeError(f"No plan found for {t['id']}: {res.status}")

    vres = validator.validate(problem, res.plan)
    if vres.status.name != 'VALID':
        raise RuntimeError(f"Invalid plan for {t['id']}: {vres.status}")

    os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
    with open(out, 'w', encoding='utf-8') as f:
        for ai in res.plan.actions:
            name = ai.action.name
            params = [p.object().name for p in ai.actual_parameters]
            f.write(f"({name} {' '.join(params)})\n")

    print(f"  wrote {out} ({len(res.plan.actions)} actions)")

print('Done')
