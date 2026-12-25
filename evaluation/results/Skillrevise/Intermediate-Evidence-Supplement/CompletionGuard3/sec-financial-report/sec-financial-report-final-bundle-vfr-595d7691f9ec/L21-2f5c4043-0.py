import json
from pathlib import Path
p=Path('/root/answers.json')
obj=json.loads(p.read_text())
print('keys', obj.keys())
print('types', {k:type(v).__name__ for k,v in obj.items()})
