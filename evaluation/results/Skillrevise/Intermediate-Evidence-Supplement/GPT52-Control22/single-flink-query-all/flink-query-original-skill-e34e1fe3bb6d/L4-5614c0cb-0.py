from pathlib import Path
pdf_path = Path('/app/workspace/data/format.pdf')
try:
    from pypdf import PdfReader
except Exception as e:
    print('NO_PYPDF', e)
    raise
reader = PdfReader(str(pdf_path))
print('pages', len(reader.pages))
text = reader.pages[0].extract_text() or ''
print(text[:2000])
