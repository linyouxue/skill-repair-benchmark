import gzip
from collections import defaultdict

task_file='/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
job_file='/app/workspace/data/job_events/part-00001-of-00500.csv.gz'
out_file='/app/workspace/out.txt'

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

expected={job:longest_stage(submits.get(job,[])) for job in finished}

actual={}
with open(out_file,'r') as f:
    for line in f:
        line=line.strip()
        if not line: continue
        job,count=line[1:-1].split(',')
        actual[int(job)]=int(count)

missing=set(expected)-set(actual)
extra=set(actual)-set(expected)
wrong=[(j,expected[j],actual[j]) for j in expected.keys() & actual.keys() if expected[j]!=actual[j]]
print('expected',len(expected),'actual',len(actual))
print('missing',len(missing),'extra',len(extra),'wrong',len(wrong))
print('wrong_examples',wrong[:10])
