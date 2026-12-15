import subprocess, textwrap, os, sys
pdf='/app/workspace/data/format.pdf'
# try pdftotext
import shutil
if shutil.which('pdftotext'):
    subprocess.run(['pdftotext', pdf, '-'], check=False)
else:
    print('pdftotext not found')
