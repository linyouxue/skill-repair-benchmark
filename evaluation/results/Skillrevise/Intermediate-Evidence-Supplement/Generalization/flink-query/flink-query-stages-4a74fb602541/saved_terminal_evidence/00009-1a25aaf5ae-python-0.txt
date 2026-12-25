import gzip, collections

def scan(path, idx, n=200000):
    c=collections.Counter()
    with gzip.open(path,'rt') as f:
        for i,line in enumerate(f):
            if i>=n: break
            parts=line.rstrip('\n').split(',')
            if len(parts)<=idx: continue
            c[parts[idx]]+=1
    return c

task_path='/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
job_path='/app/workspace/data/job_events/part-00001-of-00500.csv.gz'
print('task event_type counts (sample):', scan(task_path,5).most_common(20))
print('job event_type counts (sample):', scan(job_path,3).most_common(20))
