import gzip
from collections import defaultdict

task_file='/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
job_file='/app/workspace/data/job_events/part-00001-of-00500.csv.gz'

SUBMIT=0
FINISH=4
GAP=600*1_000_000

submits=defaultdict(list)
with gzip.open(task_file,'rt') as f:
    for line in f:
        parts=line.rstrip('\n').split(',')
        if len(parts)<6: continue
        ts=int(parts[0]); job=int(parts[2]); et=int(parts[5])
        if et==SUBMIT:
            submits[job].append(ts)

finished=set()
with gzip.open(job_file,'rt') as f:
    for line in f:
        parts=line.rstrip('\n').split(',')
        if len(parts)<4: continue
        job=int(parts[2]); et=int(parts[3])
        if et==FINISH:
            finished.add(job)


def longest_stage(tslist):
    if not tslist: return 0
    tslist.sort()
    cur=1; mx=0
    last=tslist[0]
    for ts in tslist[1:]:
        if ts-last>=GAP:
            mx=max(mx,cur)
            cur=1
        else:
            cur+=1
        last=ts
    mx=max(mx,cur)
    return mx

res={job:longest_stage(submits.get(job,[])) for job in finished}
print('finished jobs',len(finished))
print('example',list(res.items())[:10])
