import json,subprocess,time,hashlib,fcntl
from pathlib import Path
r=Path(__file__).resolve().parent.parent
lock=(r/'audit/generalization-queue.lock').open('w')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
manifest=json.loads((r/'audit/frozen_skill_manifest.json').read_text())['bundle_sha256']
for split in ['scale','stages','combined']:
 for n in range(1,4):
  rid=f'skilltta-flink-{split}-r{n:03d}'
  out=r/'rollouts'/split/'jobs/skilltta'/rid
  if out.exists():
   raise RuntimeError('Existing attempt requires audit before resume: '+str(out))
  bundle=r/'frozen_skill/flink-query'
  actual={str(p.relative_to(bundle)):hashlib.sha256(p.read_bytes()).hexdigest() for p in bundle.rglob('*') if p.is_file()}
  assert actual==manifest,'Frozen skill changed'
  started=time.time()
  print(json.dumps({'event':'starting','split':split,'rollout_id':rid,'time':started}),flush=True)
  with (r/'audit'/f'queue-{rid}.log').open('xb') as f:
   p=subprocess.run(['bash',str(r/'method_source/launch_flink_rollout.sh'),split,rid],stdout=f,stderr=subprocess.STDOUT)
  row={'split':split,'rollout_id':rid,'launcher_exit_code':p.returncode,'started_epoch':started,'finished_epoch':time.time(),'result_path':str(out/'benchmark_result.json')}
  result=out/'benchmark_result.json'
  if result.exists():
   d=json.loads(result.read_text());row.update({k:d.get(k) for k in ['execution_ok','task_passed','reward','error','error_category','trajectory_complete','iteration_accounting_complete']})
  (r/'audit'/f'queue-{rid}.json').write_text(json.dumps(row,indent=2)+'\n')
  print(json.dumps(row),flush=True)
  if not result.exists():
   raise RuntimeError('No formal result; stop queue for infrastructure review')
print('QUEUE_COMPLETE',flush=True)
