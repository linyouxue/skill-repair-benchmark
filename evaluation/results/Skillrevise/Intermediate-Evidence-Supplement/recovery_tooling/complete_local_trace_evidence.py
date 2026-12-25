"""Package missing saved traces offline. No model, shell payload or verifier calls."""
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import tarfile
import publish_meeting_results as ex

D=Path('/mnt/d/project/skillrevise-handoff-experiments')
OUT=D/'results/Intermediate-Evidence-Supplement'
read=lambda p:json.loads(p.read_text())
sha=lambda b:hashlib.sha256(b).hexdigest()
sources=read(D/'.cache/delivery-review/sources.private.json')
doc=read(OUT/'delivery_index.json')
for env in [D/'.env.unified.local',Path('/home/eraser/skillrevise-handoff-experiments/.env.unified.local')]:
 if env.exists():
  for line in env.read_text().splitlines():
   if '=' not in line or line.lstrip().startswith('#'):continue
   k,v=line.split('=',1);v=v.strip().strip('"\'')
   if re.search('KEY|SECRET|TOKEN|PASSWORD',k) and len(v)>12 and not v.startswith(('$','<')):ex.secrets.add(v)
receipts=[]
previous=read(OUT/'saved_trace_completion.json') if (OUT/'saved_trace_completion.json').exists() else []
previous_ids={r['run'] for r in previous}
for r in doc['runs']:
 if r['block']=='Archive':continue
 missing=[k for k in ['acp_trajectory.jsonl','llm_trajectory.jsonl'] if not r.get(k,{}).get('repository')]
 if not missing and r['run'] not in previous_ids:continue
 if r['run'] in previous_ids:missing=['acp_trajectory.jsonl','llm_trajectory.jsonl']
 src=Path(sources[r['source_key']]);folder=OUT/r['block']/r['condition']/r['run']
 target=folder/'saved_execution.tar.gz'
 entries=[]
 paths=[src/'trajectory'/n for n in missing]
 paths += [src/n for n in ['executor_request.json','benchmark_result.json','config.json','actual_image_identity.json','results.jsonl','result.json','timing.json','rewards.jsonl']]
 paths += list((src/'trainer').glob('*.jsonl'))
 paths += list((src/'inputs/skills').rglob('*'))
 paths += list((src/'verifier').rglob('*'))
 for p in paths:
  if not p.is_file() or p.is_symlink():continue
  rel=p.relative_to(src).as_posix()
  raw=p.read_bytes();clean=ex.clean(raw)
  if p.name in missing:
   assert sha(raw)==r[p.name]['sha256'],r['run']
   for line in clean.splitlines():json.loads(line)
  entries.append((rel,raw,clean))
 assert all(any(n.endswith('/'+m) for n,b,c in entries) for m in missing)
 with tarfile.open(target,'w:gz') as t:
  for n,b,c in entries:
   info=tarfile.TarInfo(n);info.size=len(c);t.addfile(info,io.BytesIO(c))
 with tarfile.open(target) as t:
  for n,b,c in entries:assert t.extractfile(n).read()==c
 ref=dict(supplement_path=target.relative_to(OUT).as_posix(),archive_sha256=sha(target.read_bytes()))
 manifest=[]
 for n,b,c in entries:
  manifest.append(dict(member=n,source_sha256=sha(b),published_sha256=sha(c),bytes=len(c),sanitized=b!=c))
  if n.startswith('trajectory/'):
   r[n.split('/')[-1]]['repository']=dict(ref,member=n)
  if n.startswith('verifier/'):
   for f in r['files']:
    if f['path']==n:f['repository']=dict(ref,member=n,published_sha256=sha(c))
 inventory=[x for x in manifest if x['member'].startswith('inputs/skills/')]
 inventory_file=folder/'loaded_input_inventory.json'
 inventory_file.write_text(json.dumps(dict(run=r['run'],files=inventory,note='Saved input bytes, not independent proof of native Skill loading.'),indent=2)+'\n')
 r['input_inventory']=inventory_file.relative_to(OUT).as_posix()
 r['evidence_links']['loaded_skill']=r['input_inventory']
 r['evidence_links']['execution']={k:r[k]['repository'] for k in ['acp_trajectory.jsonl','llm_trajectory.jsonl']}
 r['evidence_links']['score']=[f['repository'] for f in r['files'] if f['kind']=='scoring' and f['repository']]
 receipt=dict(run=r['run'],archive=ref,members=manifest,redacted_members=sum(x['sanitized'] for x in manifest),input_files=len(inventory))
 (folder/'saved_execution_manifest.json').write_text(json.dumps(receipt,indent=2)+'\n')
 (folder/'record.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
 receipts.append(receipt)
 print(r['run'],len(entries),len(inventory),flush=True)
(OUT/'delivery_index.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n')
(OUT/'saved_trace_completion.json').write_text(json.dumps(receipts,indent=2)+'\n')
print('Completed',len(receipts),'saved runs; redactions',ex.redactions)
