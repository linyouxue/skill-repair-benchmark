import gzip, csv
from collections import defaultdict

# Jobs that FINISHED
finished = set()
with gzip.open('data/job_events/part-00001-of-00500.csv.gz', 'rt') as f:
    for row in csv.reader(f):
        if row[3] == '4':
            finished.add(int(row[2]))
print(f"Jobs that FINISHED: {len(finished)}")

# For each finished job, compute longest stage from SUBMITs
GAP = 10 * 60 * 1_000_000
submits_by_job = defaultdict(list)
with gzip.open('data/task_events/part-00001-of-00500.csv.gz', 'rt') as f:
    for row in csv.reader(f):
        if row[5] == '0':
            jid = int(row[2])
            t = int(row[0])
            submits_by_job[jid].append(t)

results = {}
for jid in finished:
    times = sorted(submits_by_job.get(jid, []))
    if not times:
        continue
    # also truncate to events <= finish time (not strictly necessary since inputs cover same window)
    cur = 1
    best = 1
    for i in range(1, len(times)):
        if times[i] - times[i-1] >= GAP:
            if cur > best: best = cur
            cur = 1
        else:
            cur += 1
    if cur > best: best = cur
    results[jid] = best

print(f"Expected output rows: {len(results)}")

# Compare with actual output
actual = {}
with open('/tmp/out.txt') as f:
    for line in f:
        line = line.strip().strip('()')
        a, b = line.split(',')
        actual[int(a)] = int(b)

print(f"Actual output rows: {len(actual)}")
mismatches = 0
for jid, exp in results.items():
    if actual.get(jid) != exp:
        mismatches += 1
        if mismatches <= 5:
            print(f"MISMATCH job={jid} expected={exp} got={actual.get(jid)}")
missing = set(results) - set(actual)
extra = set(actual) - set(results)
print(f"Mismatches: {mismatches}, Missing in output: {len(missing)}, Extra in output: {len(extra)}")
if extra:
    for e in list(extra)[:5]:
        print(f"  extra: job={e} count={actual[e]}")
