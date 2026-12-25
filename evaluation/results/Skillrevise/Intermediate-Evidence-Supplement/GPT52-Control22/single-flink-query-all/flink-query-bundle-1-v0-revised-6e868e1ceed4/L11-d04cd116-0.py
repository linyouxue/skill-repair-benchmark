import gzip, csv
from collections import Counter

def count_types(path, idx, n=200000):
    c=Counter()
    with gzip.open(path,'rt',newline='') as f:
        r=csv.reader(f)
        for i,row in enumerate(r):
            if not row: continue
            if len(row)<=idx: continue
            c[row[idx]]+=1
            if i>=n: break
    return c

task='/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
job='/app/workspace/data/job_events/part-00001-of-00500.csv.gz'
print('task eventType counts (first 200k):', count_types(task,5,200000).most_common())
print('job eventType counts (first 200k):', count_types(job,3,200000).most_common())
