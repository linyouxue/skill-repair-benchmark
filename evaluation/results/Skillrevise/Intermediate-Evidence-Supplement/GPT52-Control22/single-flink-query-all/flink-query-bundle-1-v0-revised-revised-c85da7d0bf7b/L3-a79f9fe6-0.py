import gzip, itertools
for path in ['/app/workspace/data/task_events/part-00001-of-00500.csv.gz','/app/workspace/data/job_events/part-00001-of-00500.csv.gz']:
    print('FILE',path)
    with gzip.open(path,'rt',encoding='utf-8',errors='replace') as f:
        for i,line in zip(range(5),f):
            print(line.strip())
    print('---')
