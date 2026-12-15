from pypdf import PdfReader
r=PdfReader('/app/workspace/data/format.pdf')
print('pages',len(r.pages))
for i in range(min(2,len(r.pages))):
    t=r.pages[i].extract_text()
    print('--- page',i+1,'---')
    print(t[:2000])
