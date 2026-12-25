from pyperplan.planner import search_plan
from pyperplan.search import breadth_first_search

sol = search_plan('airport/domain02.pddl','airport/task02.pddl', breadth_first_search, None)
print('len', len(sol) if sol else None)
for op in sol:
    print(op.name)
