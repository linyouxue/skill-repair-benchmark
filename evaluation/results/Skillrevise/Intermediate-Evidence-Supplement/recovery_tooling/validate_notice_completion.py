"""Validate new evidence without rescoring or modifying historical source."""
import hashlib,json,re,os
from pathlib import Path
R=Path(__file__).resolve().parents[1];D=R/'results/Intermediate-Evidence-Supplement'
if os.name=='nt':D=Path('\\\\?\\'+str(D))
read=lambda p:json.loads(p.read_text(encoding='utf8'))
sha=lambda b:hashlib.sha256(b).hexdigest()
original={sha(r['source'].encode()):r for r in read(R/'.cache/delivery-review/scan.private.json')}
runs=read(D/'delivery_index.json')['runs'];checked=0
for r in runs:
 assert r['outcome']==original[r['source_key']]['outcome'],r['run']
 if r['block']=='Archive':continue
 checked+=1
 for key in ['run_configuration','artifact_audit','startup_catalog_evidence']:
  assert (D/r[key]).is_file(),(r['run'],key)
 if r.get('editor_recovery'):
  x=read(D/r['editor_recovery']['index'])
  for f in x['files']:
   b=(D/f['output']).read_bytes();assert sha(b)==f['sha256'] and len(b)==f['bytes']
for f in D.rglob('*.json'):json.loads(f.read_text(encoding='utf8'))
for r in read(D/'control_dialogue_reexecution.json'):
 path=next(D.glob('GPT52-Control22/*/'+r['original_run']+'/regenerated_control_example'))
 for n,h in r['files'].items():assert sha((path/n).read_bytes())==h,n
 assert r['network']=='none'
for p in D.rglob('*'):
 if p.is_file() and p.suffix not in ['.gz']:
  b=p.read_bytes()
  assert not re.search(rb'(?<![A-Za-z0-9])(?:sk-[A-Za-z0-9_-]{24,}|AKIA[A-Z0-9]{16}|-----BEGIN (?:OPENSSH |RSA )?PRIVATE KEY)',b),str(p)
print('PASS original outcomes unchanged',checked,'formal rows; JSON/hash/reconstruction/provenance checks')
