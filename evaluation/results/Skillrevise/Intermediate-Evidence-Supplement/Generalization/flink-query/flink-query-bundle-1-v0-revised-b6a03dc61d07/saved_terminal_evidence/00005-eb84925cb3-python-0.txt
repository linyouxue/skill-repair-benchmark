from pypdf import PdfReader
r=PdfReader('/app/workspace/data/format.pdf')
print('pages',len(r.pages))
for i in range(min(3,len(r.pages))):
    print('\n--- page',i+1,'---')
    t=r.pages[i].extract_text() or ''
    print(t[:4000])
