from pyperplan.planner import search_plan
from pyperplan.search import breadth_first_search

sol = search_plan('airport/domain01.pddl','airport/task01.pddl', breadth_first_search, None)
for op in sol:
    print(op.name)
