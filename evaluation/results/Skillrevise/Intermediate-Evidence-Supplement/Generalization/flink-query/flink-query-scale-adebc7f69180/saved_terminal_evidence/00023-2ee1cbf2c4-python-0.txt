import re
p='/tmp/longest_session_out.txt'
rx=re.compile(r'^\([0-9]+,[0-9]+\)$')
seen=set();bad=0;dup=0;lines=0
for line in open(p):
  line=line.strip();
  if not line: continue
  lines+=1
  if not rx.match(line): bad+=1
  job=int(line[1:line.index(',')])
  if job in seen: dup+=1
  seen.add(job)
print('lines',lines,'bad',bad,'dup',dup)
