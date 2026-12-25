import json
from pathlib import Path

data=json.loads(Path('network.json').read_text())
print('reserve column_info',data.get('column_info',{}).get('reserve'))
