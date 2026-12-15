import sys
from pathlib import Path
pdf_path=Path('/app/workspace/data/format.pdf')
print('exists',pdf_path.exists(), 'size',pdf_path.stat().st_size)
try:
    from pypdf import PdfReader
    r=PdfReader(str(pdf_path))
    print('pages',len(r.pages))
    txt=r.pages[0].extract_text()[:2000]
    print(txt)
except Exception as e:
    print('pypdf failed',e)
    try:
        import pdfplumber
        with pdfplumber.open(str(pdf_path)) as pdf:
            print('pages',len(pdf.pages))
            print(pdf.pages[0].extract_text()[:2000])
    except Exception as e2:
        print('pdfplumber failed',e2)
