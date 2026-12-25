import sys
from pathlib import Path
p=Path('/app/workspace/data/format.pdf')
print('exists',p.exists(),'size',p.stat().st_size)
