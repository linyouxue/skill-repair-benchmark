from pypdf import PdfReader
reader=PdfReader('/app/workspace/data/format.pdf')
print('pages',len(reader.pages))
# search for 'task_events' and 'job_events'
for i,p in enumerate(reader.pages):
    txt=p.extract_text() or ''
    if 'task_events' in txt or 'job_events' in txt:
        print('\n--- page',i+1,'---')
        # print around sections
        lines=[l.rstrip() for l in txt.splitlines()]
        for j,l in enumerate(lines):
            if 'task_events' in l or 'job_events' in l:
                start=max(0,j-10); end=min(len(lines),j+80)
                print('\n'.join(lines[start:end]))
                break
