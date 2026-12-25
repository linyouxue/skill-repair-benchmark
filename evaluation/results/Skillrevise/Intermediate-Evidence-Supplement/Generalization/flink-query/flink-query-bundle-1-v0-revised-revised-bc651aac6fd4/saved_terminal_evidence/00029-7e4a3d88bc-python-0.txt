import gzip
p='/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
# gather timestamps around lines 410-440
lines={}
with gzip.open(p,'rt') as f:
    for i,line in enumerate(f,1):
        if 405<=i<=440:
            parts=line.rstrip('\n').split(',')
            lines[i]=int(parts[0])
        if i>440:
            break
print('line->ts')
for i in range(405,441):
    print(i,lines[i])
print('non_monotonic_pairs')
prev=None
for i in range(405,441):
    if prev is not None and lines[i]<prev:
        print('decrease at',i,'from',prev,'to',lines[i])
    prev=lines[i]
