import subprocess, textwrap, os, sys
from pathlib import Path
pdf='/app/workspace/data/format.pdf'
# try pdftotext if available
import shutil
if shutil.which('pdftotext'):
    out = subprocess.check_output(['pdftotext','-layout',pdf,'-'])
    print(out.decode('utf-8','ignore')[:4000])
else:
    print('pdftotext not found')
