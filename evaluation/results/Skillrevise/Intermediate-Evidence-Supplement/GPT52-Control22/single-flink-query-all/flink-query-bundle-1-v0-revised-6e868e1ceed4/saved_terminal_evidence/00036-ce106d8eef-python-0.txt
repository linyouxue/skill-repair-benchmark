import gzip,csv
from collections import defaultdict

task_path='/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
job_path='/app/workspace/data/job_events/part-00001-of-00500.csv.gz'
GAP=600*1_000_000

submits=defaultdict(list)
with gzip.open(task_path,'rt',newline='') as f:
    r=csv.reader(f)
    for row in r:
        if not row: continue
        if row[5] != '0':
            continue
        ts=int(row[0]); job=int(row[2])
        submits[job].append(ts)

terminal=set()
with gzip.open(job_path,'rt',newline='') as f:
    r=csv.reader(f)
    for row in r:
        if not row: continue
        et=row[3]
        if et in ('3','4','5'):
            terminal.add(int(row[2]))

res={}
for job in terminal:
    ts_list=sorted(submits.get(job, []))
    maxc=0
    cur=0
    last=None
    for ts in ts_list:
        if last is None or ts-last>=GAP:
            maxc=max(maxc,cur)
            cur=0
        cur+=1
        last=ts
    maxc=max(maxc,cur)
    res[job]=maxc

print('terminal jobs',len(terminal),'results',len(res))
for job,c in list(sorted(res.items())[:15]):
    print(job,c)
print('max longest stage overall',max(res.values()) if res else None)
