"""Install only missing small plotting wheels; keep all writes on D, no model calls."""
import json,os,shutil,subprocess,time
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments');O=D/'runs/remaining26-reexecution-20261216-r1';target=D/'.cache/remaining14-extra';temp=D/'.cache/remaining26-install-tmp';temp.mkdir(exist_ok=True)
requirements=['matplotlib==3.8.4','contourpy==1.3.2','cycler==0.12.1','fonttools==4.59.0','kiwisolver==1.4.9','pyparsing==3.3.2']
rec=dict(start=time.time(),requirements=requirements,target=str(target),scope='Independent task plotting dependency adaptation; no source algorithm changes; pinned matplotlib matches frozen drone recipe',state='installing')
try:
 assert shutil.disk_usage(D).free>=11*1024**3,'D start reserve11GiB'
 env=dict(os.environ,TMPDIR=str(temp),UV_CACHE_DIR=str(D/'.cache/remaining26-wheel-cache'),PYTHONDONTWRITEBYTECODE='1')
 with (O/'plot_install.stdout').open('wb') as out,(O/'plot_install.stderr').open('wb') as err:
  p=subprocess.Popen(['/home/eraser/.local/bin/uv','pip','install','--python','/home/eraser/skillrevise-handoff-experiments/.venv/bin/python','--target',str(target),'--no-deps','--only-binary',':all:',*requirements],env=env,stdout=out,stderr=err);start=time.monotonic()
  while p.poll() is None:
   if shutil.disk_usage(D).free<10.5*1024**3 or time.monotonic()-start>900:p.terminate();p.wait(timeout=15);raise RuntimeError('D/time dependency reserve')
   time.sleep(1)
 assert p.returncode==0,'Wheel install failed; retain logs';rec.update(state='ready',returncode=0)
 cfg=json.loads((O/'extra_dependency_configuration.json').read_text());cfg['python_paths']=['/plot-deps',*cfg['python_paths']];cfg['docker_mount_args']=['-v',str(target)+':/plot-deps:ro'];cfg['plotting_requirements']=requirements;(O/'extra_dependency_configuration.json').write_text(json.dumps(cfg,indent=2)+'\n')
except Exception as e:rec.update(state='blocked',error=str(e))
rec['end']=time.time();(O/'plot_dependency_provisioning.json').write_text(json.dumps(rec,indent=2)+'\n');print(json.dumps(rec),flush=True)
