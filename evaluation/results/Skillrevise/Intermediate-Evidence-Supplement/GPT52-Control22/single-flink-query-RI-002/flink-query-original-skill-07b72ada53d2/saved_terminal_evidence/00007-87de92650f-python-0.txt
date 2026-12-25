from pathlib import Path
pdf_path = Path('/app/workspace/data/format.pdf')
try:
    from pypdf import PdfReader
except Exception as e:
    print('NO_PYPDF', e)
    raise
r = PdfReader(str(pdf_path))
print('pages', len(r.pages))
for i in range(min(3, len(r.pages))):
    print('\n=== PAGE', i+1, '===')
    t = r.pages[i].extract_text() or ''
    print(t[:4000])
