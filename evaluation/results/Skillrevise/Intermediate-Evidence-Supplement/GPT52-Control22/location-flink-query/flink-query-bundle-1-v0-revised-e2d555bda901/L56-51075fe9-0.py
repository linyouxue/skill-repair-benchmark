import re
path='/app/workspace/out.txt'
pat=re.compile(r'^\((\d+),(\d+)\)$')
with open(path) as f:
    bad=[]
    for i,line in enumerate(f,1):
        line=line.rstrip('\n')
        m=pat.match(line)
        if not m:
            bad.append((i,line))
            if len(bad)>=5:
                break
        else:
            a,b=int(m.group(1)),int(m.group(2))
            if a<0 or b<0:
                bad.append((i,line))
                if len(bad)>=5:
                    break
print('bad',len(bad))
if bad:
    print(bad)
