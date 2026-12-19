"""After Scala exits, verify the final frozen GPT Druid build and archive evidence."""
import json,subprocess,sys,time
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments');O=D/'runs/remaining26-reexecution-20261216-r1'
status=O/'remaining3_final_verifier_status.json';log=O/'remaining3_final_verifier.log'
def save(state,**extra):status.write_text(json.dumps(dict(state=state,time=time.time(),**extra),indent=2)+'\n')
if '--launch' in sys.argv:
 if status.exists():raise SystemExit('Existing final verifier queue retained')
 with log.open('ab') as out:p=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve())],stdout=out,stderr=subprocess.STDOUT,start_new_session=True)
 print(json.dumps(dict(pid=p.pid,log=str(log))));raise SystemExit
try:
 save('waiting_for_scala_queue_to_finish')
 deadline=time.monotonic()+22000
 while True:
  prior=json.loads((O/'remaining3_transport_fix_status.json').read_text())
  if prior['state'] in ['execution_ended_acceptance_pending','blocked']:break
  if time.monotonic()>deadline:raise RuntimeError('Scala wait budget exhausted; no concurrent service startup')
  time.sleep(10)
 save('gpt_druid_real_service_verification_r10')
 p=subprocess.run([sys.executable,'-B',str(D/'scripts/verify_remaining4_druid_services.py'),'808fe8194a52','--attempt=r10'])
 save('refreshing_independent_program_evidence',verifier_worker_returncode=p.returncode)
 q=subprocess.run([sys.executable,'-B',str(D/'scripts/publish_remaining26_reexecution_progress.py')])
 # Official hard gate is separate from independent semantic trajectory review.
 root=O/'model_rollouts_r2'
 validator=Path('/home/eraser/skill-repair-benchmark/.agents/skills/benchflow-experiment-review/scripts/validate_run_artifacts.py')
 if root.exists():
  report=subprocess.run([sys.executable,'-B',str(validator),str(root),'--json'],capture_output=True,timeout=120)
  (O/'scala_r2_official_artifact_gate.json').write_bytes(report.stdout)
  (O/'scala_r2_official_artifact_gate.stderr').write_bytes(report.stderr)
  gate=report.returncode
 else:gate=None
 save('serial_execution_ended_pending_acceptance_review',refresh_returncode=q.returncode,scala_artifact_gate_returncode=gate)
except Exception as exc:save('blocked',error=type(exc).__name__+': '+str(exc));raise
