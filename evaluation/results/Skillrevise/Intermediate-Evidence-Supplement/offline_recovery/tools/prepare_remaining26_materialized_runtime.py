"""Explicitly label current-input independent runtime adaptations; no execution."""
import hashlib,json,subprocess
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments');O=D/'runs/remaining26-reexecution-20261216-r1'
read=lambda p:json.loads(p.read_text())
rows=read(O/'additional_materialized_routes.json')
for r in rows:
 task=r['task']
 # Reuse a read-only existing runtime; this is NOT the original task image.
 tag='bf__jpg-ocr-stat:latest' if task=='xlsx-recover-data' else 'bf__energy-ac-optimal-power-flow:latest'
 if task=='software-dependency-audit':tag='python:3.12-slim'
 if task in ['simpo-code-reproduction','quantum-numerical-simulation']:continue
 identity=subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',tag],text=True).strip()
 assert r['task_digest_current']==r['source_digest'],'Input task recipe drift requires separate review'
 assert r['input_mappings']
 for f in r['input_mappings']:
  assert hashlib.sha256(Path(f['source']).read_bytes()).hexdigest()==f['sha256']
 r['route']=dict(tasks_root='/home/eraser/skillsbench-unified-overlay-gpt52fail39/tasks',image_id=identity,available_tag=tag)
 r['adaptation']='Independent saved-program reproduction: existing scientific/Excel runtime instead of unavailable old task image; materialize byte-checked frozen task COPY inputs before executing. This is not historical-environment certification and cannot replace its score.'
 r['status']='ready_for_explicit_materialization_and_module_preflight'
(O/'materialized_runtime_routes.json').write_text(json.dumps(rows,indent=2)+'\n')
print('Prepared explicit current-input runtime routes',sum(bool(r.get('route')) for r in rows))
