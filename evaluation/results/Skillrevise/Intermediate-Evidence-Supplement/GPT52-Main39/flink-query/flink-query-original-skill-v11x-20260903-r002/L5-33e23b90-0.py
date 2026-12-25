import sys
from pathlib import Path
pdf=Path('/app/workspace/data/format.pdf')
print('size',pdf.stat().st_size)
