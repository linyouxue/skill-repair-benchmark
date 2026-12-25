import gzip, csv
from collections import defaultdict

task_file = '/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
job_file = '/app/workspace/data/job_events/part-00001-of-00500.csv.gz'

submits = defaultdict(list)
with gzip.open(task_file, 'rt') as f:
    for row in csv.reader(f):
        if row[5] == '0':  # SUBMIT
            submits[int(row[2])].append(int(row[0]))

finished = set()
with gzip.open(job_file, 'rt') as f:
    for row in csv.reader(f):
        if row[3] == '4':  # FINISH
            finished.add(int(row[2]))

GAP = 600 * 1_000_000
results = {}
for job_id, ts_list in submits.items():
    if job_id not in finished:
        continue
    ts_list.sort()
    longest = 1
    cur = 1
    for i in range(1, len(ts_list)):
        if ts_list[i] - ts_list[i-1] > GAP:
            if cur > longest: longest = cur
            cur = 1
        else:
            cur += 1
    if cur > longest: longest = cur
    results[job_id] = longest

# Read Flink output
flink_results = {}
with open('/tmp/out.txt') as f:
    for line in f:
        line = line.strip()
        if not line: continue
        s = line.strip('()')
        a, b = s.split(',')
        flink_results[int(a)] = int(b)

print("Python entries:", len(results))
print("Flink entries:", len(flink_results))
# Compare
mismatches = []
for k, v in results.items():
    if k not in flink_results:
        mismatches.append((k, v, 'MISSING'))
    elif flink_results[k] != v:
        mismatches.append((k, v, flink_results[k]))
for k in flink_results:
    if k not in results:
        mismatches.append((k, 'EXTRA', flink_results[k]))

print("Mismatches:", len(mismatches))
for m in mismatches[:20]:
    print(m)
