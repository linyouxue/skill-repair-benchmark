import re,sys
p='/tmp/out_verify.txt'
pat=re.compile(r'^\(\d+,\d+\)$')
bad=[]
with open(p) as f:
    for i,line in enumerate(f,1):
        if not pat.match(line.strip()):
            bad.append((i,line.strip()))
            if len(bad)>=5:
                break
print('lines', sum(1 for _ in open(p)))
print('bad_examples', bad)
