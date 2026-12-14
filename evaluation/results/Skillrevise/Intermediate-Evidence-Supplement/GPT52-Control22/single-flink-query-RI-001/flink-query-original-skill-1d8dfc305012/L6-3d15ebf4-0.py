try:
    from pypdf import PdfReader
except Exception as e:
    print('NO_PYPDF',e)
    raise
reader = PdfReader('/app/workspace/data/format.pdf')
print('pages',len(reader.pages))
text='\n'.join((reader.pages[i].extract_text() or '') for i in range(min(3,len(reader.pages))))
print(text[:6000])
