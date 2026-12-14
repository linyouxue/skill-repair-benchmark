import gzip, csv, re
from collections import defaultdict

task_path = '/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
job_path = '/app/workspace/data/job_events/part-00001-of-00500.csv.gz'

# Collect SUBMIT task events per job
submits = defaultdict(list)  # jobId -> [timestamps]
with gzip.open(task_path, 'rt') as f:
    for row in csv.reader(f):
        ts = int(row[0])
        job = int(row[2])
        et = int(row[5]) if row[5] else -1
        if et == 0:  # SUBMIT
            submits[job].append(ts)

# Terminal set
TERMINAL = {2, 3, 4, 5, 6}
terminated = set()
all_job_events = defaultdict(list)
with gzip.open(job_path, 'rt') as f:
    for row in csv.reader(f):
        ts = int(row[0])
        job = int(row[2])
        et = int(row[3]) if row[3] else -1
        all_job_events[job].append(et)
        if et in TERMINAL:
            terminated.add(job)

print("Jobs with submits:", len(submits))
print("Jobs terminated:", len(terminated))
print("Jobs with both:", len(set(submits) & terminated))

GAP = 600 * 1_000_000
expected = {}
for job in terminated:
    ts = sorted(submits.get(job, []))
    if not ts:
        continue
    best = cur = 1
    for i in range(1, len(ts)):
        if ts[i] - ts[i-1] <= GAP:
            cur += 1
        else:
            best = max(best, cur)
            cur = 1
    best = max(best, cur)
    expected[job] = best

print("Expected lines:", len(expected))

# Compare with produced output
actual = {}
with open('/tmp/out.txt') as f:
    for line in f:
        line = line.strip()
        m = re.match(r'\((\d+),(\d+)\)', line)
        if m:
            actual[int(m.group(1))] = int(m.group(2))
print("Actual lines:", len(actual))

missing = set(expected) - set(actual)
extra = set(actual) - set(expected)
mismatched = {k:(expected[k], actual[k]) for k in expected if k in actual and expected[k] != actual[k]}
print("Missing:", len(missing), list(missing)[:5])
print("Extra:", len(extra), list(extra)[:5])
print("Mismatched:", len(mismatched), list(mismatched.items())[:5])

# Validate line schema
with open('/tmp/out.txt') as f:
    bad = 0
    for line in f:
        if not re.match(r'^\(\d+,\d+\)$', line.strip()):
            bad += 1
            print("Bad line:", repr(line))
            if bad > 3: break
    print("Bad lines:", bad)

# Zero-value rows?
zeros = sum(1 for v in actual.values() if v == 0)
print("Zero-valued rows:", zeros)
