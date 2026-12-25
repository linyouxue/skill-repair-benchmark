"""Serial remaining evidence queue; no diagnosis, no best-of selection."""
import json,os,shutil,subprocess,sys,time
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments');O=D/'runs/remaining26-reexecution-20261216-r1';ROOT=Path('/home/eraser/skillrevise-handoff-experiments')
status=O/'remaining3_transport_fix_status.json';log=O/'remaining3_transport_fix.log'
def save(state,**data):status.write_text(json.dumps(dict(state=state,time=time.time(),free_bytes=shutil.disk_usage(D).free,**data),indent=2)+'\n')
if '--launch' in sys.argv:
 if status.exists():raise SystemExit('Existing queue retained')
 with log.open('ab') as out:p=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve())],cwd=ROOT,stdout=out,stderr=subprocess.STDOUT,start_new_session=True)
 print(json.dumps(dict(pid=p.pid,log=str(log))));raise SystemExit
try:
 plans=json.loads((O/'private_plan.json').read_text());gpt=next(p for p in plans if p['run'].endswith('808fe8194a52'))
 first=O/'programs-druid-service-r9'/gpt['run']/'receipt.json';deadline=time.monotonic()+900
 save('waiting_for_gpt_druid_service_r9')
 while not first.exists():
  if time.monotonic()>deadline:raise RuntimeError('First verifier queue deadline')
  time.sleep(5)
 save('opus_druid_service_verification')
 p=subprocess.run([sys.executable,'-B',str(D/'scripts/verify_remaining4_druid_services.py'),'15a45932e415','--attempt=r9'])
 scratch=O/'transport_fix_tmp';scratch.mkdir(exist_ok=True)
 env=dict(os.environ,TMPDIR=str(scratch),TMP=str(scratch),TEMP=str(scratch),UV_CACHE_DIR=str(D/'.cache/remaining4-uv'),PYTHONDONTWRITEBYTECODE='1')
 for k in ['HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','http_proxy','https_proxy','all_proxy']:env.pop(k,None)
 scala=next(p for p in plans if p['run'].endswith('58863226efaa'));out=O/'model_rollouts_r2'
 assert not (out/scala['run']).exists(),'Preserve existing Scala retry, never resample'
 assert shutil.disk_usage(D).free>=15*1024**3,'Scala start reserve15GiB'
 save('scala_raw_provider_preflight_and_frozen_bundle_rollout',output=str(out/scala['run']))
 p=subprocess.run(['bash',str(D/'scripts/run_notification_evidence_worker.sh'),'gpt52','replay','--source-run',scala['source'],'--output-root',str(out)],cwd=ROOT,env=env)
 save('scala_worker_ended_pending_independent_artifact_review',returncode=p.returncode)
 q=subprocess.run([sys.executable,'-B',str(D/'scripts/publish_remaining26_reexecution_progress.py')],env=env)
 save('execution_ended_acceptance_pending',scala_returncode=p.returncode,refresh_returncode=q.returncode,note='No claim of complete/healthy model trial without deterministic and independent review')
except Exception as exc:save('blocked',error=type(exc).__name__+': '+str(exc));raise
