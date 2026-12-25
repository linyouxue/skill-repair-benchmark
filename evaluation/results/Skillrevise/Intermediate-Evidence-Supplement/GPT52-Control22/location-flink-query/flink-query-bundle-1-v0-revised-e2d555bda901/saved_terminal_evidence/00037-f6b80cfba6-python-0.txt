import gzip

def is_monotonic(path, n=20000):
    prev=None
    bad=0
    with gzip.open(path,'rt') as f:
        for i,line in enumerate(f):
            if i>=n: break
            t=int(line.split(',',1)[0])
            if prev is not None and t<prev:
                bad+=1
                if bad<5:
                    print('decrease',path,'line',i,'prev',prev,'now',t)
            prev=t
    print(path,'checked',min(n,i+1),'bad',bad)

is_monotonic('/app/workspace/data/task_events/part-00001-of-00500.csv.gz')
is_monotonic('/app/workspace/data/job_events/part-00001-of-00500.csv.gz')
