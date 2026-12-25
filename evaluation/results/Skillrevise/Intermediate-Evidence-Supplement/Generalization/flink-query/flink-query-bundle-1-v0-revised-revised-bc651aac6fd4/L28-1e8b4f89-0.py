import gzip
job=6252337607

task_file='/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
job_file='/app/workspace/data/job_events/part-00001-of-00500.csv.gz'

submit_lines=[]
with gzip.open(task_file,'rt') as f:
    for i,line in enumerate(f,1):
        p=line.rstrip('\n').split(',')
        if len(p)<6: continue
        if int(p[2])==job and int(p[5])==0:
            submit_lines.append((i,int(p[0])))

finish_lines=[]
with gzip.open(job_file,'rt') as f:
    for i,line in enumerate(f,1):
        p=line.rstrip('\n').split(',')
        if len(p)<4: continue
        if int(p[2])==job and int(p[3])==4:
            finish_lines.append((i,int(p[0])))

print('submit_lines',submit_lines)
print('finish_lines',finish_lines)
print('max_task_ts_overall?')
