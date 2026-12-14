import gzip
for p in ['/app/workspace/data/task_events/part-00001-of-00500.csv.gz','/app/workspace/data/job_events/part-00001-of-00500.csv.gz']:
    print('FILE',p)
    with gzip.open(p,'rt') as f:
        for i in range(5):
            print(f.readline().strip())
    print()
