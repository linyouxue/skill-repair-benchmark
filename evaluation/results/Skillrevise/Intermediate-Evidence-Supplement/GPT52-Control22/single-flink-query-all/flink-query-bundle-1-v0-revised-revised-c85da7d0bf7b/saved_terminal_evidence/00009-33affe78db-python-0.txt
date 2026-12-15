import gzip,collections

def uniq(path,idx,limit=200000):
    c=collections.Counter()
    with gzip.open(path,'rt',encoding='utf-8',errors='replace') as f:
        for i,line in enumerate(f):
            parts=line.rstrip('\n').split(',')
            if len(parts)>idx:
                c[parts[idx]]+=1
            if i>=limit-1:
                break
    return c

print('task_event_type counts (col 5)')
print(uniq('/app/workspace/data/task_events/part-00001-of-00500.csv.gz',5,limit=200000).most_common())
print('job_event_type counts (col 3)')
print(uniq('/app/workspace/data/job_events/part-00001-of-00500.csv.gz',3,limit=200000).most_common())
