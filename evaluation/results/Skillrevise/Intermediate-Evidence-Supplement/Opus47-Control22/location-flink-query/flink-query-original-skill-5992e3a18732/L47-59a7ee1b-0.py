import gzip
from collections import defaultdict

jobs = defaultdict(list)
with gzip.open('/app/workspace/data/task_events/part-00001-of-00500.csv.gz', 'rt') as f:
    for line in f:
        p = line.rstrip('\n').split(',')
        if p[5] == '0':  # SUBMIT
            jobs[p[2]].append(int(p[0]))

finished = set()
with gzip.open('/app/workspace/data/job_events/part-00001-of-00500.csv.gz', 'rt') as f:
    for line in f:
        p = line.rstrip('\n').split(',')
        if p[3] == '4':
            finished.add(p[2])

GAP = 600_000_000  # 10 minutes in microseconds
multistage = []
for j, ts in jobs.items():
    if j not in finished:
        continue
    ts.sort()
    stages = [1]
    for i in range(1, len(ts)):
        if ts[i] - ts[i-1] > GAP:
            stages.append(1)
        else:
            stages[-1] += 1
    if len(stages) > 1:
        multistage.append((j, stages, max(stages)))

multistage.sort(key=lambda x: -len(x[1]))
for j, s, m in multistage[:10]:
    print(f"job={j} stages={s} max={m}")
