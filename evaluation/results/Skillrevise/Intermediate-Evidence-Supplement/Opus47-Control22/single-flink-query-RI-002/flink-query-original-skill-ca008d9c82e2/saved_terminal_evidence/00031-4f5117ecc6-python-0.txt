import gzip, csv
GAP = 600 * 1_000_000  # micros

task_path='/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
job_path ='/app/workspace/data/job_events/part-00001-of-00500.csv.gz'

# finish times of jobs
finish_times = {}
with gzip.open(job_path,'rt') as f:
    for row in csv.reader(f):
        ts = int(row[0]); jid = int(row[2]); et = int(row[3])
        if et == 4:  # keep the latest FINISH to mimic Flink behavior (timer overwrites)
            finish_times[jid] = ts

# submit events per jobId sorted by time
subs = {}
with gzip.open(task_path,'rt') as f:
    for row in csv.reader(f):
        ts = int(row[0]); jid = int(row[2]); et = int(row[5])
        if et == 0:
            subs.setdefault(jid, []).append(ts)

results = {}
for jid, finish in finish_times.items():
    tsl = subs.get(jid, [])
    # only consider submits up to finish time inclusive
    tsl = [t for t in tsl if t <= finish]
    if not tsl:
        continue
    best = 1
    cur = 1
    last = tsl[0]
    for t in tsl[1:]:
        if t - last > GAP:
            if cur > best: best = cur
            cur = 1
        else:
            cur += 1
        last = t
    if cur > best: best = cur
    results[jid] = best

print("python results:", len(results))

flink = {}
with open('/tmp/out.txt') as f:
    for line in f:
        line = line.strip().strip('()')
        a,b = line.split(',')
        flink[int(a)] = int(b)

print("flink results:", len(flink))

only_py = set(results) - set(flink)
only_fl = set(flink) - set(results)
print("only in python:", len(only_py), "only in flink:", len(only_fl))
diffs = [(k, results[k], flink[k]) for k in results if k in flink and results[k] != flink[k]]
print("mismatched counts:", len(diffs))
for d in diffs[:20]: print(d)
