"""Continue one serial batch in background, preserve each attempt, refresh evidence."""
import json,os,shutil,subprocess,sys,time
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments');O=D/'runs/remaining26-reexecution-20261216-r1';R=Path('/home/eraser/skillrevise-handoff-experiments');S=D/'scripts'
read=lambda p:json.loads(p.read_text());save=lambda p,x:p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def status(stage,**kw):save(O/'continuation_status.json',dict(stage=stage,time=time.time(),**kw))
def run(name,args):
 with (O/(name+'.log')).open('ab',buffering=0) as log:
  env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',TMPDIR=str(D/'.cache/remaining26-install-tmp'),UV_CACHE_DIR=str(D/'.cache/remaining26-wheel-cache'))
  p=subprocess.Popen([sys.executable,'-B',*map(str,args)],cwd=R,stdout=log,stderr=subprocess.STDOUT,start_new_session=True,env=env)
  status(name,pid=p.pid)
  while p.poll() is None:
   time.sleep(15)
  return p.returncode
pid=int(sys.argv[1]);status('waiting_for_existing_serial_queue',existing_pid=pid)
while Path('/proc/'+str(pid)+'/cmdline').exists() and b'execute_remaining26_saved_programs.py' in Path('/proc/'+str(pid)+'/cmdline').read_bytes():time.sleep(15)
start=time.monotonic()
while not (O/'dependency_provisioning.json').exists():
 if time.monotonic()-start>660:status('blocked_dependency_setup_no_receipt');sys.exit(2)
 time.sleep(10)
if read(O/'dependency_provisioning.json')['state']!='ready':
 run('retry_fixed_dependency_setup',[S/'install_remaining26_bounded_dependencies.py'])
 if read(O/'dependency_provisioning.json')['state']!='ready':status('blocked_dependency_setup',receipt=str(O/'dependency_provisioning.json'));sys.exit(2)
run('refresh_progress_before_followup',[S/'publish_remaining26_reexecution_progress.py'])
progress=read(D/'results/Intermediate-Evidence-Supplement/remaining26_new_execution_progress_20261216.json')
remaining=[r['source_run'][-12:] for r in progress['records'] if r['state']!='new_deliverables_ready' and r['action_class']=='saved_program_build_or_verifier']
# The completed paratransit program is never rerun just to retry its scorer.
remaining=[s for s in remaining if s!='e3c369b77511']
run('followup_saved_programs_r3',[S/'execute_remaining26_saved_programs.py','--attempt=r3',*remaining])
run('refresh_progress_after_followup',[S/'publish_remaining26_reexecution_progress.py'])
with (O/'publication.log').open('ab',buffering=0) as publication_log:
 publication=subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File','D:\\project\\skillrevise-handoff-experiments\\scripts\\publish_remaining26_checkpoint.ps1'],cwd=R,stdout=publication_log,stderr=subprocess.STDOUT)
save(O/'publication_status.json',dict(returncode=publication.returncode,verified=publication.returncode==0,log=str(O/'publication.log')))
pending_models=[r for r in read(O/'private_plan.json') if r['action_class']=='model_rollout']
assert len(pending_models)==1
space=shutil.disk_usage(D).free
save(O/'model_rollout_safety_status.json',dict(source_run=pending_models[0]['run'],stage='deferred_D_space' if space<15*1024**3 else 'ready_for_raw_provider_preflight_and_frozen_rollout',free_GiB=space/1024**3,required_GiB=15,model_calls=0,source=pending_models[0]['source'],command=['bash',str(S/'run_notification_evidence_worker.sh'),'gpt52','replay','--source-run',pending_models[0]['source'],'--output-root',str(O/'model_rollouts')]))
status('program_batch_ended_review_remaining_blockers',D_free_GiB=space/1024**3,progress='results/Intermediate-Evidence-Supplement/remaining26_new_execution_progress_20261216.json',model_not_started=True)
print('Batch ended; original scores unchanged; blockers are explicit, not claimed complete.',flush=True)
