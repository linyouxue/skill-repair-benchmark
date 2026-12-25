from pypdf import PdfReader
path='/app/workspace/data/format.pdf'
reader=PdfReader(path)
print('pages',len(reader.pages))
text='\n'.join((reader.pages[i].extract_text() or '') for i in range(min(3,len(reader.pages))))
print(text[:4000])
