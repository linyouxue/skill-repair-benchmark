import re
from collections import Counter
path='/app/workspace/out.txt'
pat=re.compile(r'^\([0-9]+,[0-9]+\)$')
jobids=[]
malformed=0
with open(path,'r',encoding='utf-8') as f:
    for line in f:
        line=line.strip('\n')
        if not line: continue
        if not pat.match(line):
            malformed+=1
            continue
        jid=int(line[1:line.index(',')])
        jobids.append(jid)

c=Counter(jobids)
dup=sum(1 for k,v in c.items() if v>1)
print('lines',len(jobids),'malformed',malformed,'duplicate_jobIds',dup)
