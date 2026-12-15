"""Saved configuration and input inventories. Unknown versions stay unknown."""
import json,hashlib
from pathlib import Path
import publish_meeting_results as ex
D=Path('/mnt/d/project/skillrevise-handoff-experiments')
out=D/'results/Intermediate-Evidence-Supplement'
read=lambda p:json.loads(p.read_text())
sha=lambda b:hashlib.sha256(b).hexdigest()
sources=read(D/'.cache/delivery-review/sources.private.json')
doc=read(out/'delivery_index.json')
allrows=[]
for env in [D/'.env.unified.local',Path('/home/eraser/skillrevise-handoff-experiments/.env.unified.local')]:
 if env.exists():
  import re
  for l in env.read_text().splitlines():
   if '=' in l and not l.lstrip().startswith('#'):
    k,v=l.split('=',1);v=v.strip().strip('"\'')
    if re.search('KEY|TOKEN|SECRET|PASSWORD',k) and len(v)>12 and not v.startswith(('$','<')):ex.secrets.add(v)
for r in doc['runs']:
 if r['block']=='Archive':continue
 src=Path(sources[r['source_key']]);folder=out/r['block']/r['condition']/r['run']
 records={};files=[]
 for name in ['executor_request.json','config.json','benchmark_result.json','actual_image_identity.json']:
  p=src/name
  if p.exists():
   b=p.read_bytes();clean=ex.clean(b);parsed=json.loads(clean)
   records[name]=dict(source_sha256=sha(b),sanitized_sha256=sha(clean),content=parsed)
 for p in sorted((src/'inputs/skills').rglob('*')):
  if p.is_file() and not p.is_symlink():files.append(dict(path=p.relative_to(src).as_posix(),sha256=sha(p.read_bytes()),bytes=p.stat().st_size))
 req=records.get('executor_request.json',{}).get('content',{})
 bundle_hash=sha(json.dumps(files,sort_keys=True).encode()) if files else None
 meta=dict(run=r['run'],saved_configuration=records,saved_inputs=files,input_manifest_sha256=bundle_hash,task_digest=req.get('task_digest'),limits=['Saved input file inventory is not independent proof of native loading.','Task digest/model fields are copied from saved request, never inferred.','No exact historical verifier source version asserted unless present in the saved configuration.'])
 (folder/'run_config_and_inputs.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n')
 row=dict(block=r['block'],condition=r['condition'],run=r['run'],files=len(files),task_digest=req.get('task_digest'),config=(folder/'run_config_and_inputs.json').relative_to(out).as_posix(),input_manifest_sha256=bundle_hash)
 allrows.append(row);r['run_configuration']=row['config']
 (folder/'record.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
(out/'run_configuration_index.json').write_text(json.dumps(allrows,indent=2)+'\n')
(out/'delivery_index.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n')
print('configured',len(allrows),'inputs',sum(r['files'] for r in allrows),'unknown_task_digest',sum(not r['task_digest'] for r in allrows))
