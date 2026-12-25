import json
from pathlib import Path
p=Path('/root/2025-q3/FORM13F_metadata.json')
obj=json.loads(p.read_text())
print(obj.keys())
print('sample:', list(obj.items())[:2])
