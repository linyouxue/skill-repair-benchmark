import inspect, pyperplan.planner as planner
src = inspect.getsource(planner)
for i,line in enumerate(src.splitlines(),1):
    if 'print' in line or 'Plan' in line or 'solution' in line.lower():
        pass
print('len', len(src.splitlines()))
# show tail around possible print
for i,line in enumerate(src.splitlines(),1):
    if 'print_solution' in line or 'write' in line and 'plan' in line:
        print(i, line)
