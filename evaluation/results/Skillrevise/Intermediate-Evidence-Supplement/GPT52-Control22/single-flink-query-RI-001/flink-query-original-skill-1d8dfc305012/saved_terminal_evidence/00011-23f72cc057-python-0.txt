import gzip

def check(path, n=10000):
    last=-1
    bad=0
    with gzip.open(path,'rt',encoding='utf-8',errors='ignore') as f:
        for i,line in enumerate(f):
            ts=int(line.split(',',1)[0])
            if ts<last:
                bad+=1
                if bad<5:
                    print('out_of_order',path,'line',i,'ts',ts,'last',last)
            last=ts
            if i>=n: break
    print(path,'checked',n,'bad',bad)

check('/app/workspace/data/task_events/part-00001-of-00500.csv.gz', n=200000)
check('/app/workspace/data/job_events/part-00001-of-00500.csv.gz', n=200000)
