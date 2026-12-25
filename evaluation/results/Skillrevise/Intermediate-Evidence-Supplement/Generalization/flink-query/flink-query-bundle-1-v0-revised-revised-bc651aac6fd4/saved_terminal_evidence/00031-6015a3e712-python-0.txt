import gzip
p='/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
prev=None
min_dec=None
count_dec=0
max_back=0
at=None
with gzip.open(p,'rt') as f:
    for i,line in enumerate(f,1):
        ts=int(line.split(',',1)[0])
        if prev is not None and ts<prev:
            count_dec+=1
            back=prev-ts
            if back>max_back:
                max_back=back
                at=(i,prev,ts)
        prev=ts
print('decreases',count_dec,'max_back_micros',max_back,'at',at)
