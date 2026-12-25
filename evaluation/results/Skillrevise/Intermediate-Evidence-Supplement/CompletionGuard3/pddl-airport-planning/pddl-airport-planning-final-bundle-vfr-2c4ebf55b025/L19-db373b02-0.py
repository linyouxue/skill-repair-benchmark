from pyperplan.planner import search_plan
from pyperplan.search import breadth_first_search

domain='airport/domain01.pddl'
problem='airport/task01.pddl'
sol = search_plan(domain, problem, breadth_first_search, None)
print('solution len', len(sol))
op=sol[0]
print('op type', type(op))
print('dir', [a for a in dir(op) if not a.startswith('_')])
print('name', op.name)
# show if operator has params or associated action
for attr in ['args','parameters','operator','action','preconditions','effects']:
    if hasattr(op, attr):
        print(attr, getattr(op, attr))
