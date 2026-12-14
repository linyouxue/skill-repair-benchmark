import gzip
# Verify job 6252214921 with expected 90
submits = []
with gzip.open("/app/workspace/data/task_events/part-00001-of-00500.csv.gz", "rt") as f:
    for line in f:
        parts = line.rstrip("\n").split(",")
        if parts[2] == "6252214921" and parts[5] == "0":
            submits.append(int(parts[0]))
# find finish ts for the job
finish_ts = None
with gzip.open("/app/workspace/data/job_events/part-00001-of-00500.csv.gz", "rt") as f:
    for line in f:
        parts = line.rstrip("\n").split(",")
        if parts[2] == "6252214921" and parts[3] == "4":
            finish_ts = int(parts[0]); break
print("total submits:", len(submits), "finish_ts:", finish_ts)
submits.sort()
GAP = 10*60*1_000_000
# only consider submits with ts <= finish_ts
relevant = [s for s in submits if s <= finish_ts]
print("relevant submits:", len(relevant))
# compute max stage
cur = 0; mx = 0; last = None
for t in relevant:
    if last is None or t - last > GAP:
        if cur > mx: mx = cur
        cur = 1
    else:
        cur += 1
    last = t
if cur > mx: mx = cur
print("expected longest stage:", mx)
