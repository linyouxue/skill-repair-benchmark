"""Try the exact frozen QuTiP wheel without building a new task image."""
import json,os,shutil,subprocess,time
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments');O=D/'runs/remaining26-reexecution-20261216-r1';target=D/'.cache/remaining14-qutip';read=lambda p:json.loads(p.read_text())
record=dict(start=time.time(),requirement='qutip==4.7.6',target=str(target),scope='Exact frozen task QuTiP version, binary-only cp312 install; no image rebuild or model calls',state='preflight')
try:
 assert shutil.disk_usage(D).free>=11*1024**3,'D reserve'
 env=dict(os.environ,TMPDIR=str(D/'.cache/remaining26-install-tmp'),UV_CACHE_DIR=str(D/'.cache/remaining26-wheel-cache'))
 with (O/'qutip_install.stdout').open('wb') as out,(O/'qutip_install.stderr').open('wb') as err:
  p=subprocess.Popen(['/home/eraser/.local/bin/uv','pip','install','--python','/home/eraser/skillrevise-handoff-experiments/.venv/bin/python','--target',str(target),'--no-deps','--only-binary',':all:','qutip==4.7.6'],env=env,stdout=out,stderr=err);start=time.monotonic()
  while p.poll() is None:
   if time.monotonic()-start>600 or shutil.disk_usage(D).free<10.5*1024**3:p.terminate();p.wait(15);raise RuntimeError('Dependency guard')
   time.sleep(1)
 assert p.returncode==0,'No compatible binary or installation failure; no source build attempted'
 metadata=next(target.glob('qutip-*.dist-info/METADATA')).read_text();record['declared_requirements']=[l for l in metadata.splitlines() if l.startswith('Requires-Dist:')]
 cache=read(O/'offline_dependencies.json')['cache_records'];scipy=next(r for r in cache if r['name']=='scipy' and r['version']=='1.11.4' and 'cp312' in r['python_abi'])
 cfg=dict(python_paths=['/quantum-deps','/quantum-scipy'],docker_mount_args=['-v',str(target)+':/quantum-deps:ro','-v',scipy['site_packages']+':/quantum-scipy:ro'],scope='Frozen qutip4.7.6 with compatible cached scipy1.11.4 and numpy1.26.4; task Docker pip resolver also requires scipy<1.13',scipy=scipy)
 (O/'quantum_dependency_configuration.json').write_text(json.dumps(cfg,indent=2)+'\n');record.update(state='ready',returncode=0)
except Exception as e:record.update(state='blocked',error=str(e))
record['end']=time.time();(O/'quantum_dependency_provisioning.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record),flush=True)
