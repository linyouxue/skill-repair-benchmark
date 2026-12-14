import gzip
job=6265645256
p='/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
ev=[]
with gzip.open(p,'rt') as f:
    for line in f:
        parts=line.rstrip('\n').split(',')
        if len(parts)<6: continue
        if int(parts[2])==job:
            ev.append((int(parts[0]), parts[3], parts[4], parts[5]))
print('count',len(ev))
print(ev)
