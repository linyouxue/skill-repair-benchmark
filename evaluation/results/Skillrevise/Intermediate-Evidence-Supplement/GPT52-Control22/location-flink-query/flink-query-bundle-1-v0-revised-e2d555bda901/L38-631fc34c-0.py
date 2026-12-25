import gzip
from collections import defaultdict

task_file='/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
job_file='/app/workspace/data/job_events/part-00001-of-00500.csv.gz'

SUBMIT=0
FINISH=4
GAP_US=600*1_000_000

# finished jobs
finished=set()
with gzip.open(job_file,'rt') as f:
    for line in f:
        parts=line.strip().split(',')
        if len(parts)<4: continue
        job=int(parts[2])
        ev=int(parts[3])
        if ev==FINISH:
            finished.add(job)

# collect submit times per job (sorted already)
submits=defaultdict(list)
with gzip.open(task_file,'rt') as f:
    for line in f:
        p=line.strip().split(',')
        if len(p)<6: continue
        job=int(p[2])
        ev=int(p[5])
        if ev==SUBMIT:
            ts=int(p[0])
            submits[job].append(ts)

# compute max stage size
max_stage={}
for job,ts_list in submits.items():
    if not ts_list:
        continue
    cur=1
    best=1
    prev=ts_list[0]
    for ts in ts_list[1:]:
        if ts-prev>GAP_US:
            best=max(best,cur)
            cur=1
        else:
            cur+=1
        prev=ts
    best=max(best,cur)
    max_stage[job]=best

# output some
out=[]
for job in sorted(finished)[:10]:
    out.append((job,max_stage.get(job,0)))
print('finished jobs',len(finished),'submit jobs',len(submits),'intersection',len([j for j in finished if j in max_stage]))
print('first10',out)
