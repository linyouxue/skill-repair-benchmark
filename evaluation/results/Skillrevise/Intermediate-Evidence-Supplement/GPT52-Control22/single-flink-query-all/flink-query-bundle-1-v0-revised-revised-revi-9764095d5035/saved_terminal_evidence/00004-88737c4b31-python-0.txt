import sys
from pathlib import Path
pdf_path=Path('/app/workspace/data/format.pdf')
try:
    from pypdf import PdfReader
except Exception as e:
    print('pypdf import failed:', e)
    sys.exit(1)
reader=PdfReader(str(pdf_path))
print('pages', len(reader.pages))
for i in range(min(3,len(reader.pages))):
    text=reader.pages[i].extract_text() or ''
    print('--- page', i+1, '---')
    print(text[:4000])
