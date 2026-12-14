import inspect, re
import pyperplan.planner as planner
src = inspect.getsource(planner).splitlines()
print('lines', len(src))
# show lines that likely output the plan
pat = re.compile(r'(print\(|write\(|solution|plan)')
for i,line in enumerate(src,1):
    if pat.search(line) and 'logger' not in line:
        print(f'{i}: {line}')
