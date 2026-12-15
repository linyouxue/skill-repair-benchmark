import re
p='/app/workspace/out.txt'
pat=re.compile(r'^\([0-9]+,[0-9]+\)$')
with open(p,'r',encoding='utf-8') as f:
    bad=[]
    for i,line in enumerate(f,1):
        line=line.rstrip('\n')
        if not line: continue
        if not pat.match(line):
            bad.append((i,line))
            if len(bad)>=5:
                break
print('bad_lines',len(bad))
if bad:
    print('examples',bad)
