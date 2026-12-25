"""Delete only the verified expired, failed uv scratch tree, never experiment data."""
import json,shutil,time
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments');p=D/'.cache/remaining26-install-tmp/.tmpprckv5'
assert p.resolve()==p and p.parent==D/'.cache/remaining26-install-tmp'
assert json.loads((D/'runs/remaining26-reexecution-20261216-r1/dependency_provisioning.json').read_text())['state']=='ready'
for cmd in Path('/proc').glob('[0-9]*/cmdline'):
 try:text=cmd.read_bytes()
 except OSError:continue
 assert b'install_remaining26_bounded_dependencies.py' not in text,'Installer still active'
files=0;size=0;links=0
for f in p.rglob('*'):
 if f.is_symlink():
  assert f.resolve().is_relative_to(p),'Scratch symlink escapes scratch tree';links+=1
 elif f.is_file():files+=1;size+=f.stat().st_size
assert size<700*1024**2 and files>0
shutil.rmtree(p)
out=dict(removed=str(p),files=files,bytes=size,links_unlinked=links,reason='Expired failed no-cache dependency download; installed ready dependencies and all experiment records preserved',recoverability='Re-downloadable package scratch, not moved to recycle bin',time=time.time())
(D/'runs/remaining26-reexecution-20261216-r1/expired_download_cleanup.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out))
