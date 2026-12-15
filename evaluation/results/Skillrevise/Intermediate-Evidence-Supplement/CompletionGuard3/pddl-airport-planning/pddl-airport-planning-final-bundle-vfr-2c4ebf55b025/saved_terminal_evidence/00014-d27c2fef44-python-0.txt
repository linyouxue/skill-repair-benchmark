import inspect, pyperplan
import pyperplan.planner as planner
print('pyperplan', getattr(pyperplan,'__version__','unknown'))
print('planner file', inspect.getsourcefile(planner))
