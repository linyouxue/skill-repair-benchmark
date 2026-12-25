from pypdf import PdfReader
path='/app/workspace/data/format.pdf'
reader=PdfReader(path)
print('pages',len(reader.pages))
for i in range(min(3,len(reader.pages))):
    text=reader.pages[i].extract_text() or ''
    print('\n--- page',i+1,'---')
    print(text[:4000])
