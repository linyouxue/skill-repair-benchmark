from pathlib import Path
pdf_path=Path('/app/workspace/data/format.pdf')
try:
    from pypdf import PdfReader
except Exception as e:
    print('pypdf import failed:', e)
    raise
reader=PdfReader(str(pdf_path))
print('pages', len(reader.pages))
text='\n'.join((reader.pages[i].extract_text() or '') for i in range(min(5,len(reader.pages))))
print(text[:8000])
