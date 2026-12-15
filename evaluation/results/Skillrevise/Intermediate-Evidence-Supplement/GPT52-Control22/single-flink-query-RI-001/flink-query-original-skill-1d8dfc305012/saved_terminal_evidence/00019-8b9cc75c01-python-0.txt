import gzip
from collections import defaultdict

TASK='/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
JOB='/app/workspace/data/job_events/part-00001-of-00500.csv.gz'
THRESH_US=600*1_000_000

submit_ts=defaultdict(list)
with gzip.open(TASK,'rt',encoding='utf-8',errors='ignore') as f:
    for line in f:
        parts=line.rstrip('\n').split(',')
        if len(parts)<6: continue
        event_type=parts[5]
        if event_type!='0':
            continue
        ts=int(parts[0])
        job=int(parts[2])
        submit_ts[job].append(ts)

finished=set()
with gzip.open(JOB,'rt',encoding='utf-8',errors='ignore') as f:
    for line in f:
        parts=line.rstrip('\n').split(',')
        if len(parts)<4: continue
        if parts[3]=='4':
            finished.add(int(parts[2]))

out={}
for job,ts_list in submit_ts.items():
    if job not in finished:
        continue
    ts_list.sort()
    curr=0
    best=0
    last=None
    for ts in ts_list:
        if last is not None and ts-last>=THRESH_US:
            best=max(best,curr)
            curr=0
        curr+=1
        last=ts
    best=max(best,curr)
    out[job]=best

print('finished jobs with submits',len(out))
for job in list(sorted(out))[:10]:
    print(job,out[job])
