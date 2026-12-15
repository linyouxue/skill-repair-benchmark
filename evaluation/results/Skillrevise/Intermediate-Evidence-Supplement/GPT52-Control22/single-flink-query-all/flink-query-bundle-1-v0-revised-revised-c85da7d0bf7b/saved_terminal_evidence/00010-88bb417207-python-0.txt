import gzip

def check(path,limit=200000):
    prev=None
    bad=0
    with gzip.open(path,'rt') as f:
        for i,line in enumerate(f):
            ts=int(line.split(',',1)[0])
            if prev is not None and ts<prev:
                bad+=1
                if bad<5:
                    print('non-monotonic at',i,'prev',prev,'ts',ts)
            prev=ts
            if i>=limit-1:
                break
    print(path,'checked',limit,'bad',bad)

check('/app/workspace/data/task_events/part-00001-of-00500.csv.gz')
check('/app/workspace/data/job_events/part-00001-of-00500.csv.gz')
