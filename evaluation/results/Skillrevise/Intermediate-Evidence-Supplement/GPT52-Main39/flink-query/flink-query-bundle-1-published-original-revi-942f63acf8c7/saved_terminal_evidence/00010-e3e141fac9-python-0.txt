import gzip
from itertools import islice

def check(path, n=20000):
    prev=None
    bad=0
    with gzip.open(path,'rt') as f:
        for i,line in enumerate(islice(f,n)):
            if not line.strip():
                continue
            ts=int(line.split(',',1)[0])
            if prev is not None and ts < prev:
                bad+=1
                if bad<5:
                    print('out of order at',i,'prev',prev,'ts',ts)
            prev=ts
    print(path,'checked',n,'bad',bad)

check('/app/workspace/data/task_events/part-00001-of-00500.csv.gz')
check('/app/workspace/data/job_events/part-00001-of-00500.csv.gz')
