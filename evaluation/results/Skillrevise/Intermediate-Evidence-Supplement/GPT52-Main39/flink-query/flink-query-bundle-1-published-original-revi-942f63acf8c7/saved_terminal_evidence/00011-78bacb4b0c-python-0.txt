import gzip, collections
from itertools import islice

def types(path, n=200000):
    c=collections.Counter()
    with gzip.open(path,'rt') as f:
        for line in islice(f,n):
            if not line.strip():
                continue
            parts=line.rstrip('\n').split(',')
            c[int(parts[3])] += 1
    print(path, 'types', c)

types('/app/workspace/data/job_events/part-00001-of-00500.csv.gz', n=50000)
types('/app/workspace/data/task_events/part-00001-of-00500.csv.gz', n=50000)
