import gzip
# Build ground-truth
GAP = 10*60*1_000_000
# Get finish timestamps for jobs (first FINISH per job)
finishes = {}
with gzip.open("/app/workspace/data/job_events/part-00001-of-00500.csv.gz", "rt") as f:
    for line in f:
        p = line.rstrip("\n").split(",")
        jid = p[2]; et = p[3]; ts = int(p[0])
        if et == "4":
            if jid not in finishes:
                finishes[jid] = ts
# Collect submits per job up to finish_ts
subs = {j: [] for j in finishes}
with gzip.open("/app/workspace/data/task_events/part-00001-of-00500.csv.gz", "rt") as f:
    for line in f:
        p = line.rstrip("\n").split(",")
        if p[5] != "0": continue
        jid = p[2]
        if jid in finishes:
            ts = int(p[0])
            if ts <= finishes[jid]:
                subs[jid].append(ts)

truth = {}
for j, ts_list in subs.items():
    ts_list.sort()
    cur = 0; mx = 0; last = None
    for t in ts_list:
        if last is None or t - last > GAP:
            if cur > mx: mx = cur
            cur = 1
        else:
            cur += 1
        last = t
    if cur > mx: mx = cur
    truth[j] = mx

# Load output
got = {}
with open("/tmp/out.txt") as f:
    for line in f:
        line = line.strip()
        if not line: continue
        s = line.strip("()")
        a, b = s.split(",")
        got[a] = int(b)

print("truth count:", len(truth), "got count:", len(got))
mismatch = 0
for j, v in truth.items():
    if got.get(j) != v:
        mismatch += 1
        if mismatch < 20:
            print(f"MISMATCH job={j} truth={v} got={got.get(j)}")
print("Mismatches:", mismatch)

# Check for extras
extras = set(got.keys()) - set(truth.keys())
print("extras in output not in truth:", len(extras))
