"""Read-only validation followed by refreshing the supplement checksum list."""
import csv,hashlib,io,json,re,tarfile,os
from pathlib import Path
D=Path(__file__).resolve().parents[1]/'results/Intermediate-Evidence-Supplement'
if os.name=='nt':D=Path('\\\\?\\'+str(D))
sha=lambda b:hashlib.sha256(b).hexdigest()
read=lambda p:json.loads(p.read_text(encoding='utf8'))
receipts=read(D/'saved_trace_completion.json')
assert len(receipts)==7
for r in receipts:
 p=D/r['archive']['supplement_path']
 assert sha(p.read_bytes())==r['archive']['archive_sha256']
 with tarfile.open(p) as t:
  for f in r['members']:
   m=t.getmember(f['member']);assert m.isfile() and '..' not in Path(m.name).parts and not m.name.startswith('/')
   b=t.extractfile(m).read();assert sha(b)==f['published_sha256'] and len(b)==f['bytes']
   if m.name.endswith('trajectory.jsonl'):
    for line in b.splitlines():json.loads(line)
   assert not re.search(rb'(?<![a-zA-Z0-9])(?:sk-[A-Za-z0-9_-]{24,}|AKIA[A-Z0-9]{16}|-----BEGIN (?:OPENSSH |RSA )?PRIVATE KEY)',b)
doc=read(D/'delivery_index.json')
assert not [r['run'] for r in doc['runs'] if r['block']!='Archive' and any(not r.get(k,{}).get('repository') for k in ['acp_trajectory.jsonl','llm_trajectory.jsonl'])]
for r in read(D/'regeneration_index.json'):assert sha((D/r['output']).read_bytes())==r['sha256']
rows=[]
for p in sorted(D.rglob('*')):
 if p.is_file() and p.name!='SHA256SUMS.csv':rows.append(dict(path=p.relative_to(D).as_posix(),bytes=p.stat().st_size,sha256=sha(p.read_bytes())))
with (D/'SHA256SUMS.csv').open('w',encoding='utf8',newline='') as f:
 w=csv.DictWriter(f,['path','bytes','sha256']);w.writeheader();w.writerows(rows)
print(json.dumps(dict(verified_archives=len(receipts),files=len(rows),total_bytes=sum(r['bytes'] for r in rows),unlinked_formal_trajectories=0)))
