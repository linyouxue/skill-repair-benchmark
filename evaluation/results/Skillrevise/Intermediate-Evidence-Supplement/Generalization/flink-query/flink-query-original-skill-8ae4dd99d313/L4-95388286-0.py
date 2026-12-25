from pypdf import PdfReader
reader=PdfReader('/app/workspace/data/format.pdf')
print('pages',len(reader.pages))
for i,p in enumerate(reader.pages[:3]):
    txt=p.extract_text() or ''
    print('\n--- page',i+1,'---\n')
    print(txt[:4000])
