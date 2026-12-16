"""Retry only scoring on one completed saved output; never rerun its solver."""
import hashlib,json,shutil,subprocess,time,tarfile,xml.etree.ElementTree as ET
from pathlib import Path
import yaml
D=Path('/mnt/d/project/skillrevise-handoff-experiments');O=D/'runs/remaining26-reexecution-20261216-r1';read=lambda p:json.loads(p.read_text())
plan=next(r for r in read(O/'private_plan.json') if r['run'].endswith('e3c369b77511'));run=plan['run'];source=O/'programs-r2'/run
folder=O/'programs-score-only-r1'/run;folder.mkdir(parents=True,exist_ok=True)
if (folder/'receipt.json').exists():raise SystemExit('Retain existing score-only attempt')
old=read(source/'receipt.json');rec=dict(source_run=run,task=plan['task'],block=plan['block'],model_calls=0,program_attempts=[],state='preflight',original_outcome=plan['source_outcome'],kind='independent_verifier_only_recheck',old_score_not_replaced=True,restored_from_attempt=str(source),start=time.time())
name='remaining26-score-only-e3c369b77511';created=False
def call(*args,input=None):
 p=subprocess.run(['docker',*args],input=input,capture_output=True,timeout=120)
 if p.returncode:raise RuntimeError(p.stderr.decode(errors='replace')[-500:])
 return p.stdout
try:
 assert shutil.disk_usage(D).free>=11*1024**3,'D space guard'
 route=plan['route'];task=Path(route['tasks_root'])/plan['task'];archive=source/'before_verifier.tar.gz'
 with tarfile.open(archive) as a:
  for m in a:assert m.isfile() and m.name.startswith(('root/','app/')) and '..' not in Path(m.name).parts and m.size<100*1024**2
 rec.update(source_archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),image_id=route['image_id'],task_digest=old['task_digest'])
 deps=D/'.cache/dialogue-offline-pytest';extra=D/'.cache/remaining26-python312'
 call('create','--pull=never','--name',name,'--network','none','--memory','2g','--memory-swap','2g','--cpus','2','--cap-drop','ALL','--security-opt','no-new-privileges','-v',str(deps)+':/deps:ro','-v',str(extra)+':/replay-deps:ro','-v','benchflow-openhands-runtime-v2-glibc231:/opt/benchflow/openhands-runtime:ro','--entrypoint','/bin/sh',route['image_id'],'-c','sleep 3600');created=True;call('start',name)
 call('cp',str(archive),name+':/var/tmp/saved-program-output.tar.gz');call('exec',name,'tar','-xzf','/var/tmp/saved-program-output.tar.gz','-C','/');call('cp',str(task/'verifier'),name+':/verifier')
 shutil.copyfile(archive,folder/'before_verifier.tar.gz');shutil.copyfile(source/'before_verifier.json',folder/'before_verifier.json')
 py='/opt/benchflow/openhands-runtime/python/cpython-3.12.14-linux-x86_64-gnu/bin/python3'
 text=(task/'task.md').read_text().split('---',2)[1];timeout=float(yaml.safe_load(text)['verifier']['timeout_sec']);rec['verifier_timeout_seconds']=timeout
 with (folder/'verifier.stdout').open('wb') as out,(folder/'verifier.stderr').open('wb') as err:
  p=subprocess.Popen(['docker','exec','-e','PYTHONPATH=/replay-deps:/deps','-e','PYTEST_DISABLE_PLUGIN_AUTOLOAD=1','-e','OPENBLAS_NUM_THREADS=1','-w','/tmp',name,py,'-m','pytest','/verifier','--junitxml=/tmp/recheck.xml','-p','no:cacheprovider','-rA','-v'],stdout=out,stderr=err);start=time.monotonic();stopped=None
  while p.poll() is None:
   if time.monotonic()-start>timeout or shutil.disk_usage(D).free<10*1024**3:
    stopped='fixed task timeout or D safety reserve';call('stop','-t','1',name);p.wait(timeout=15);break
   time.sleep(1)
 rec['verification']=dict(returncode=p.returncode,elapsed=time.monotonic()-start,scope='Independent verifier-only replay of frozen saved program outputs; no new program/model run; current cached dependencies, not historical score')
 if stopped:rec['verification']['stopped']=stopped
 elif p.returncode in [0,1]:
  (folder/'replay-junit.xml').write_bytes(call('exec',name,'cat','/tmp/recheck.xml'));tests=list(ET.parse(folder/'replay-junit.xml').getroot().iter('testcase'));rec['verification'].update(tests=len(tests),passed=sum(not any(n.tag in ['failure','error','skipped'] for n in t) for t in tests))
 rec['state']='independent_verifier_only_completed' if rec['verification'].get('tests') else 'verifier_only_unhealthy'
except Exception as e:rec.update(state='blocked_or_partial',error=str(e))
finally:
 if created:
  subprocess.run(['docker','stop','-t','1',name],capture_output=True,timeout=15);subprocess.run(['docker','rm',name],capture_output=True,timeout=15)
 rec['end']=time.time();(folder/'receipt.json').write_text(json.dumps(rec,indent=2)+'\n');print(rec['state'],rec.get('verification'),flush=True)
