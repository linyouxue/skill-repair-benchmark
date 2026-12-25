import gzip, csv
from collections import defaultdict

task_path = '/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
job_path = '/app/workspace/data/job_events/part-00001-of-00500.csv.gz'

submits = defaultdict(int)
with gzip.open(task_path, 'rt') as f:
    for row in csv.reader(f):
        if row[5] == '0':
            submits[int(row[2])] += 1

job_states = defaultdict(set)
with gzip.open(job_path, 'rt') as f:
    for row in csv.reader(f):
        job_states[int(row[2])].add(int(row[3]) if row[3] else -1)

# Positive-non-primary: terminated via non-FINISH terminal (e.g., KILL=5, FAIL=3, EVICT=2, LOST=6)
# with at least one SUBMIT task event. Must appear in output.
nonprimary_terminated_with_submits = []
for j, states in job_states.items():
    terminals = states & {2,3,5,6}  # all terminals except FINISH
    if terminals and 4 not in states and submits.get(j,0) > 0:
        nonprimary_terminated_with_submits.append((j, terminals, submits[j]))

print(f"Positive-non-primary candidates: {len(nonprimary_terminated_with_submits)}")
for s in nonprimary_terminated_with_submits[:5]:
    print(" ", s)

# Negative-empty: has terminal job event but zero SUBMIT task events. Must NOT appear.
negative_empty = []
for j, states in job_states.items():
    terminals = states & {2,3,4,5,6}
    if terminals and submits.get(j,0) == 0:
        negative_empty.append((j, terminals))

print(f"Negative-empty candidates: {len(negative_empty)}")
for s in negative_empty[:5]:
    print(" ", s)

# Check that produced output includes positive-non-primary and excludes negative-empty
import re
actual = {}
with open('/tmp/out.txt') as f:
    for line in f:
        m = re.match(r'^\((\d+),(\d+)\)$', line.strip())
        if m: actual[int(m.group(1))] = int(m.group(2))

if nonprimary_terminated_with_submits:
    j = nonprimary_terminated_with_submits[0][0]
    print(f"\nPositive-non-primary job {j} in output? {j in actual} value={actual.get(j)}")

if negative_empty:
    bad = [j for j,_ in negative_empty if j in actual]
    print(f"Negative-empty jobs leaked to output: {len(bad)} (should be 0)")
