import gzip
job=6252337607
p='/app/workspace/data/job_events/part-00001-of-00500.csv.gz'
ev=[]
with gzip.open(p,'rt') as f:
    for line in f:
        parts=line.rstrip('\n').split(',')
        if len(parts)<4: continue
        if int(parts[2])==job:
            ev.append((int(parts[0]),int(parts[3])))
print('events',ev)
