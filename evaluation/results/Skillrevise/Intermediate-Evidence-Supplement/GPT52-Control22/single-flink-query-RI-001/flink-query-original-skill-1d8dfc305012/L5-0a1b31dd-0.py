import subprocess, textwrap, os, sys, pathlib
pdf='/app/workspace/data/format.pdf'
out='/tmp/format.txt'
subprocess.run(['pdftotext', pdf, out], check=True)
print(open(out,'r',encoding='utf-8',errors='ignore').read()[:4000])
