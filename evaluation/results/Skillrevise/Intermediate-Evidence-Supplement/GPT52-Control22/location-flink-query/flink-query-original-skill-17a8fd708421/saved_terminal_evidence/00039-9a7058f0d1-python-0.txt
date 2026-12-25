from collections import Counter
import re
path='/tmp/out.txt'
nonzero=0
n=0
mx=0
mxline=None
for line in open(path):
    m=re.match(r"\((\d+),(\d+)\)",line.strip())
    if not m: continue
    n+=1
    c=int(m.group(2))
    if c!=0: nonzero+=1
    if c>mx:
        mx=c
        mxline=line.strip()
print('lines',n,'nonzero',nonzero,'max',mx,'example',mxline)
