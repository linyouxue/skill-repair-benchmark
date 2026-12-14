import gzip
from collections import Counter

def sample(path, n=5):
    with gzip.open(path,'rt') as f:
        for i,line in zip(range(n),f):
            print(line.strip())

def count_event_types(path, idx, limit=200000):
    c=Counter();
    with gzip.open(path,'rt') as f:
        for i,line in enumerate(f):
            if not line.strip():
                continue
            parts=line.strip().split(',')
            if len(parts)<=idx:
                continue
            c[parts[idx]] += 1
            if i+1>=limit:
                break
    return c

task_path='/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
job_path='/app/workspace/data/job_events/part-00001-of-00500.csv.gz'
print('TASK first lines:')
sample(task_path,5)
print('\nJOB first lines:')
sample(job_path,5)

# guess event_type index based on known schema: task_events event_type at col 5 (0-based) maybe.
print('\nTask event_type count at idx5 (0-based):', count_event_types(task_path,5,limit=50000).most_common())
print('Task event_type count at idx4:', count_event_types(task_path,4,limit=50000).most_common()[:10])
print('Task event_type count at idx3:', count_event_types(task_path,3,limit=50000).most_common()[:10])

print('\nJob event_type count at idx3:', count_event_types(job_path,3,limit=50000).most_common()[:10])
print('Job event_type count at idx2:', count_event_types(job_path,2,limit=50000).most_common()[:10])
print('Job event_type count at idx4:', count_event_types(job_path,4,limit=50000).most_common()[:10])
