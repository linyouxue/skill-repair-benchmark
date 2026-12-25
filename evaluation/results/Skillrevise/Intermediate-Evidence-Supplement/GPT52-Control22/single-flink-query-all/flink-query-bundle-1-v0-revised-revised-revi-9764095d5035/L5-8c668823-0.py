from pypdf import PdfReader
reader=PdfReader('/app/workspace/data/format.pdf')
print('pages', len(reader.pages))
# find lines containing 'task_events' and 'job_events'
for i,p in enumerate(reader.pages):
    txt=(p.extract_text() or '')
    if 'task_events' in txt or 'job_events' in txt:
        print('=== page', i+1, '===')
        print(txt)
