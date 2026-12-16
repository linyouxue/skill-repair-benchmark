"""Provision explicit small replay dependencies on D only; stop before reserve."""
import json,os,shutil,subprocess,time
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments');O=D/'runs/remaining26-reexecution-20261216-r1';target=D/'.cache/remaining26-python312';temp=D/'.cache/remaining26-install-tmp';temp.mkdir(exist_ok=True)
req=['numpy==1.26.4','scipy==1.13.1','pandas==2.2.3','casadi==3.8.2','python-pptx==1.0.2','openpyxl==3.1.5','PyYAML==6.0.3','pulp==2.9.0','highspy==1.16.1']
record=dict(requirements=req,target=str(target),kind='explicit_independent_dependency_adaptation',old_dependency_identity_not_asserted=True,start=time.time(),scope='NumPy pin and python-pptx/casadi versions traced from task recipe or saved observed installation; other pins independently recorded, never retroactively attributed to old execution.')
argv=['/home/eraser/.local/bin/uv','pip','install','--python','/home/eraser/skillrevise-handoff-experiments/.venv/bin/python','--target',str(target),'--cache-dir',str(D/'.cache/remaining26-wheel-cache'),'--only-binary',':all:',*req]
env=dict(os.environ,TMPDIR=str(temp),UV_CACHE_DIR=str(D/'.cache/remaining26-wheel-cache'));p=None
try:
 assert shutil.disk_usage(D).free>=11*1024**3,'Insufficient D reserve for bounded dependency provisioning'
 with (O/'dependency_install.stdout').open('wb') as out,(O/'dependency_install.stderr').open('wb') as err:
  p=subprocess.Popen(argv,env=env,stdout=out,stderr=err);start=time.monotonic()
  while p.poll() is None:
   if shutil.disk_usage(D).free<10.5*1024**3 or time.monotonic()-start>1200:
    p.terminate();p.wait(timeout=15);raise RuntimeError('Dependency D/time guard reached')
   time.sleep(1)
 record.update(returncode=p.returncode,state='ready' if p.returncode==0 else 'blocked_installation')
except Exception as e:record.update(state='blocked_installation',error=str(e))
record['end']=time.time();previous=O/'dependency_provisioning.json';history=O/'dependency-provisioning-attempts';history.mkdir(exist_ok=True)
if previous.exists():
 old=json.loads(previous.read_text());(history/(str(int(old['start']))+'.json')).write_bytes(previous.read_bytes())
(history/(str(int(record['start']))+'.json')).write_text(json.dumps(record,indent=2)+'\n');previous.write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record),flush=True)
