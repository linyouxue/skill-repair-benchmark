import gzip
job=6265645256
p='/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
with gzip.open(p,'rt') as f:
    for i,line in enumerate(f,1):
        parts=line.rstrip('\n').split(',')
        if len(parts)<6: continue
        if int(parts[2])==job and int(parts[5])==0:
            print('line',i,'ts',parts[0])
