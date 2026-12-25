import re
from pypdf import PdfReader
reader = PdfReader('/app/workspace/data/format.pdf')
text='\n'.join(page.extract_text() or '' for page in reader.pages)
print('pages', len(reader.pages))
# print sections containing 'task_events' and 'job_events'
for key in ['task_events', 'job_events', 'task event', 'job event', 'SUBMIT', 'Event type']:
    if key.lower() in text.lower():
        pass
# Find lines around occurrences
low=text.lower()
for term in ['task_events', 'job_events', 'event type', 'submit', 'finish', 'end']:
    idx=[m.start() for m in re.finditer(term, low)]
    if idx:
        print('\n=== term',term,'occurrences',len(idx),'===')
        for i in idx[:5]:
            snippet=text[max(0,i-400):i+400]
            print(snippet.replace('\n',' ')[:800])
