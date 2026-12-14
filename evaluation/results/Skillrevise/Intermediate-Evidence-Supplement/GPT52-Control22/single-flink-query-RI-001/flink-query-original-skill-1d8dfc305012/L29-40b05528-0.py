import gzip, random
from collections import defaultdict

TASK='/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
JOB='/app/workspace/data/job_events/part-00001-of-00500.csv.gz'
OUT='/tmp/longest_out.txt'
THRESH_US=600*1_000_000

submit_ts=defaultdict(list)
with gzip.open(TASK,'rt',encoding='utf-8',errors='ignore') as f:
    for line in f:
        p=line.rstrip('\n').split(',')
        if len(p)<6 or p[5] != '0':
            continue
        submit_ts[int(p[2])].append(int(p[0]))

finished=set()
with gzip.open(JOB,'rt',encoding='utf-8',errors='ignore') as f:
    for line in f:
        p=line.rstrip('\n').split(',')
        if len(p)>=4 and p[3]=='4':
            finished.add(int(p[2]))

ref={}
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
    ref[job]=best

res={}
with open(OUT,'r') as f:
    for line in f:
        line=line.strip()
        if not line: continue
        a,b=line.strip('()').split(',')
        res[int(a)]=int(b)

print('ref',len(ref),'res',len(res))
assert len(ref)==len(res)

sample=random.sample(list(ref.keys()), 20)
for j in sample:
    if ref[j]!=res.get(j):
        print('MISMATCH',j,ref[j],res.get(j))
        break
else:
    print('20-sample matches')
