import inspect, pyperplan
import pyperplan.planner as planner
print('pyperplan', pyperplan.__version__ if hasattr(pyperplan,'__version__') else 'unknown')
print('planner file', inspect.getsourcefile(planner))
