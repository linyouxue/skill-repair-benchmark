import gzip,csv

def distinct(path, idx):
    s=set(); n=0
    with gzip.open(path,'rt',newline='') as f:
        r=csv.reader(f)
        for row in r:
            if not row: continue
            if len(row)<=idx: continue
            s.add(row[idx]); n+=1
    return n,sorted(s,key=lambda x:int(x) if x.isdigit() else x)

task='/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
job='/app/workspace/data/job_events/part-00001-of-00500.csv.gz'
print('task rows, types', distinct(task,5))
print('job rows, types', distinct(job,3))
