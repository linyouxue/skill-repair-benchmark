import gzip
from pathlib import Path
for p in [Path('/app/workspace/data/task_events/part-00001-of-00500.csv.gz'), Path('/app/workspace/data/job_events/part-00001-of-00500.csv.gz')]:
    print('===', p.name, '===')
    with gzip.open(p, 'rt') as f:
        for i in range(5):
            print(f.readline().strip())
