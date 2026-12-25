import gzip
from itertools import islice
for path in ['/app/workspace/data/task_events/part-00001-of-00500.csv.gz','/app/workspace/data/job_events/part-00001-of-00500.csv.gz']:
    print('FILE',path)
    with gzip.open(path,'rt',encoding='utf-8',errors='ignore') as f:
        for line in islice(f,5):
            print(line.strip())
    print()
