"""Check each published archive/member and row linkage; no task scoring."""
import collections,hashlib,json,os,tarfile
from pathlib import Path
R=Path(__file__).resolve().parents[1];D=R/'results/Intermediate-Evidence-Supplement'
if os.name=='nt':D=Path('\\\\?\\'+str(D))
read=lambda p:json.loads(p.read_text(encoding='utf8'));sha=lambda b:hashlib.sha256(b).hexdigest()
doc=read(D/'notice110_recovery_registry.json');assert len(doc['runs'])==110
assert len({r['run'] for r in doc['runs']})==110
assert doc['counts']==dict(collections.Counter(r['status'] for r in doc['runs']))
assert doc['fully_complete'] is False
original={r['run']:r for r in read(R/'runs/notice-110-recovery-20261215-r1/plan.json')['tasks']}
n=0;archives=0
for r in doc['runs']:
 assert r['run'] in original
 for attempt in r['attempts']:
  receipt=read(D/attempt['receipt']);assert receipt['run']==r['run'];n+=1
  assert receipt['state']==attempt['state']
  for f in attempt['files']:
   b=(D/f['path']).read_bytes();assert sha(b)==f['published_sha256'] and len(b)==f['bytes']
  for f in attempt['archives']:
   b=(D/f['path']).read_bytes();assert sha(b)==f['published_sha256'];archives+=1
   with tarfile.open(D/f['path']) as archive:
    assert [m.name for m in archive]==[m['member'] for m in f['members']]
    for m in f['members']:
     member=archive.getmember(m['member']);assert member.isfile()
     raw=archive.extractfile(member).read();assert sha(raw)==m['published_sha256'] and len(raw)==m['bytes']
scores=read(D/'original_baseline_scoring_recovery.json');assert len(scores)==13
for r in scores:
 assert r['source_files']
 for f in r['source_files']:assert f['commit']=='8ba14a7a28962b095b8bdbbe7a1121d830751c50'
print('PASS 110 unique obligations,',n,'receipts,',archives,'safe archives/member hashes; 13 pinned original grades; no completion overclaim')
