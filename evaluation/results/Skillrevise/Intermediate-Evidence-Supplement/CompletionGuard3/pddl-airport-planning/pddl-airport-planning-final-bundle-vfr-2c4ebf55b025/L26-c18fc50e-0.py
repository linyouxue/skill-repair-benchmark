import json, re
from pathlib import Path

from pyperplan.planner import search_plan
from pyperplan.search import breadth_first_search, astar_search
from pyperplan import heuristics

PROBLEM_JSON = Path('problem.json')

def build_case_map(*paths: str) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for p in paths:
        txt = Path(p).read_text(errors='ignore')
        txt = re.sub(r";.*", "", txt)
        for tok in re.findall(r"[A-Za-z0-9_\-]+", txt):
            mapping.setdefault(tok.lower(), tok)
    return mapping

def normalize_plan_line(op_name: str, case_map: dict[str, str]) -> str:
    s = op_name.strip()
    if s.startswith('(') and s.endswith(')'):
        inner = s[1:-1].strip()
        parts = [case_map.get(p.lower(), p) for p in inner.split()]
        return f"({' '.join(parts)})"
    parts = [case_map.get(p.lower(), p) for p in s.split()]
    return ' '.join(parts)

def solve_one(domain: str, problem: str) -> list[str]:
    sol = search_plan(domain, problem, breadth_first_search, None)
    if sol is None:
        sol = search_plan(domain, problem, astar_search, heuristics.hFFHeuristic)
    if sol is None:
        raise RuntimeError(f"No plan found for domain={domain} problem={problem}")
    case_map = build_case_map(domain, problem)
    return [normalize_plan_line(op.name, case_map) for op in sol]

problems = json.loads(PROBLEM_JSON.read_text())
for entry in problems:
    domain = entry['domain']
    problem = entry['problem']
    out_path = Path(entry['plan_output'])
    out_path.parent.mkdir(parents=True, exist_ok=True)

    plan_lines = solve_one(domain, problem)
    out_path.write_text('\n'.join(plan_lines) + '\n')
    print(f"Wrote {out_path} with {len(plan_lines)} actions")
