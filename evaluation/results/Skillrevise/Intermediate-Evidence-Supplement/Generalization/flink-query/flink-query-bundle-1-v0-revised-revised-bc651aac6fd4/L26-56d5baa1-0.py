import gzip
job=6252337607

task_file='/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
job_file='/app/workspace/data/job_events/part-00001-of-00500.csv.gz'

sub=[]
with gzip.open(task_file,'rt') as f:
    for line in f:
        p=line.rstrip('\n').split(',')
        if len(p)<6: continue
        if int(p[2])==job and int(p[5])==0:
            sub.append(int(p[0]))

fin=[]
with gzip.open(job_file,'rt') as f:
    for line in f:
        p=line.rstrip('\n').split(',')
        if len(p)<4: continue
        if int(p[2])==job and int(p[3])==4:
            fin.append(int(p[0]))

print('submits',len(sub),'min',min(sub) if sub else None,'max',max(sub) if sub else None)
print('finish_events',fin)
print('last10_submits',sorted(sub)[-10:])
