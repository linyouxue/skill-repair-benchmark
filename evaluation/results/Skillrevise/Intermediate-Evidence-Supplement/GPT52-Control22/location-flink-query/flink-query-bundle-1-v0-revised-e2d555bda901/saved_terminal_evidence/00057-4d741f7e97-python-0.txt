import gzip
from collections import defaultdict

task_file='/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
job_file='/app/workspace/data/job_events/part-00001-of-00500.csv.gz'
out_file='/app/workspace/out.txt'

SUBMIT=0
FINISH=4
GAP_US=600*1_000_000

finished=set()
with gzip.open(job_file,'rt') as f:
    for line in f:
        parts=line.strip().split(',')
        if len(parts)<4: continue
        if int(parts[3])==FINISH:
            finished.add(int(parts[2]))

submits=defaultdict(list)
with gzip.open(task_file,'rt') as f:
    for line in f:
        p=line.strip().split(',')
        if len(p)<6: continue
        if int(p[5])==SUBMIT:
            submits[int(p[2])].append(int(p[0]))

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

out={}
with open(out_file) as f:
    for line in f:
        line=line.strip()
        if not line: continue
        job,count=line.strip('()').split(',')
        out[int(job)]=int(count)

missing=[]
mismatch=[]
for job in finished:
    exp=max_stage.get(job,0)
    got=out.get(job)
    if got is None:
        missing.append(job)
        if len(missing)<5:
            print('missing',job)
    elif got!=exp:
        mismatch.append((job,exp,got))
        if len(mismatch)<5:
            print('mismatch',job,exp,got)

print('finished',len(finished),'output',len(out),'missing',len(missing),'mismatch',len(mismatch))
