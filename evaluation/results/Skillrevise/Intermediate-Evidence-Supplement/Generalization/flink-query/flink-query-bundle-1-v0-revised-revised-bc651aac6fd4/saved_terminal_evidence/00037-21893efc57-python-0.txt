import gzip
job=6255196189
p='/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
sub=[]
with gzip.open(p,'rt') as f:
    for line in f:
        parts=line.rstrip('\n').split(',')
        if len(parts)<6: continue
        if int(parts[2])==job and int(parts[5])==0:
            sub.append(int(parts[0]))
print('submit_count',len(sub))
sub=sorted(sub)
print('submits',sub[:20])
GAP=600*1_000_000
mx=0
cur=0
last=None
for ts in sub:
    if last is None:
        cur=1
    else:
        if ts-last>=GAP:
            mx=max(mx,cur)
            cur=1
        else:
            cur+=1
    last=ts
mx=max(mx,cur)
print('offline_longest',mx)
