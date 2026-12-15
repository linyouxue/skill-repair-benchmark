"""Process-local evidence capture. Never supplies grader information to agents."""
import hashlib
import json
from pathlib import Path
import shlex

SNAPSHOT = r'''
import hashlib,json,os,sys,tarfile
from pathlib import Path
cfg=json.loads(sys.argv[1]); base=Path(cfg['base']); phase=cfg['phase']
excluded={'.git','.cache','.config','.ssh','.m2','.npm','.venv','venv','node_modules','.next','__pycache__','site-packages','target','build','dist','skills'}
roots=[Path(p) for p in cfg['roots'] if Path(p).is_dir()]
roots=sorted(set(roots),key=lambda p:len(str(p)))
roots=[p for i,p in enumerate(roots) if not any(p==q or q in p.parents for q in roots[:i])]
files={}; skipped=[]
for root in roots:
 for current,dirs,names in os.walk(root,followlinks=False):
  dirs[:]=[d for d in dirs if d not in excluded and not d.startswith('.') and not (Path(current)/d).is_symlink()]
  for name in names:
   p=Path(current)/name
   if p.is_symlink() or name.startswith('.') or p.suffix.lower() in {'.key','.pem','.p12','.pfx','.kdbx','.db','.sqlite'} or any(x in name.lower() for x in ['credential','secret','password','api_key','access_token']): continue
   try:
    size=p.stat().st_size
    if size>100*1024**2: skipped.append(dict(path=str(p),reason='100MiB per-file limit'));continue
    h=hashlib.sha256()
    with p.open('rb') as f:
     for chunk in iter(lambda:f.read(1024**2),b''): h.update(chunk)
    files[str(p)]={'sha256':h.hexdigest(),'bytes':size}
   except (OSError,PermissionError): skipped.append(dict(path=str(p),reason='unreadable'))
base.mkdir(parents=True,exist_ok=True)
baseline=base/'baseline_files.json'
if phase=='baseline': baseline.write_text(json.dumps(files));changed={}
else:
 old=json.loads(baseline.read_text()) if baseline.exists() else {}
 changed={k:v for k,v in files.items() if k not in old or v['sha256']!=old[k]['sha256']}
 total=0
 with tarfile.open(base/(phase+'.tar.gz'),'w:gz') as archive:
  for path,meta in changed.items():
   total+=meta['bytes']
   if total>1024**3: raise RuntimeError('Evidence exceeds 1GiB; retain container for explicit recovery')
   archive.add(path,arcname=path.lstrip('/'),recursive=False)
(base/(phase+'.json')).write_text(json.dumps(dict(phase=phase,roots=[str(p) for p in roots],files=files,changed=changed,skipped=skipped),indent=2))
'''


def install(rollout_class=None):
    if rollout_class is None:
        from benchflow.rollout import Rollout
        rollout_class=Rollout
    if getattr(rollout_class,'_notification_capture_installed',False): return
    execute,verify=rollout_class.execute,rollout_class.verify
    async def snapshot(self,phase):
        from uuid import uuid4
        if not hasattr(self,'_notification_capture_base'):
            self._notification_capture_base='/tmp/notification-evidence-'+uuid4().hex
        cwd=getattr(self,'_agent_cwd','/app')
        roots=['/app','/root','/output','/outputs','/workspace','/home/travis/build/failed']
        if cwd and cwd not in {'/','/tmp','/usr','/opt'}: roots.append(str(cwd))
        cfg=dict(base=self._notification_capture_base,phase=phase,roots=roots)
        # Java-only task images need not contain python3 in PATH. The pinned
        # OpenHands runtime is already mounted read-only by the executor.
        fallback='/opt/benchflow/openhands-runtime/python/cpython-3.12.14-linux-x86_64-gnu/bin/python3'
        command='if [ -x '+shlex.quote(fallback)+' ]; then CAPTURE_PY='+shlex.quote(fallback)+'; else CAPTURE_PY=python3; fi\n"$CAPTURE_PY" - '+shlex.quote(json.dumps(cfg))+' <<\'NOTIFICATION_CAPTURE_PY\'\n'+SNAPSHOT+'\nNOTIFICATION_CAPTURE_PY'
        result=await self._env.exec(command,user='root',timeout_sec=300)
        target=self._rollout_paths.rollout_dir/'evidence_capture'
        target.mkdir(parents=True,exist_ok=True)
        if result.return_code:
            self._env._keep_containers=True
            (target/(phase+'-failure.json')).write_text(json.dumps(dict(return_code=result.return_code,stderr=result.stderr,stdout=getattr(result,'stdout',None))))
            raise RuntimeError('Evidence capture failed: '+phase)
        try:
            for name in [phase+'.json']+([] if phase=='baseline' else [phase+'.tar.gz']):
                await self._env.download_file(self._notification_capture_base+'/'+name,target/name)
        except Exception:
            self._env._keep_containers=True
            raise
        if phase=='baseline':
            await self._env.download_file(self._notification_capture_base+'/baseline_files.json',target/'baseline_files.json')
    async def captured_execute(self,*args,**kwargs):
        if not getattr(self,'_notification_baseline_done',False):
            await snapshot(self,'baseline');self._notification_baseline_done=True
        try:
            return await execute(self,*args,**kwargs)
        except BaseException:
            try:
                await snapshot(self,'interrupted_agent')
            except Exception:
                pass  # Preserve original execution exception, not a made-up score.
            raise
    async def captured_verify(self,*args,**kwargs):
        if not getattr(self,'_notification_baseline_done',False):
            raise RuntimeError('No pre-agent baseline for evidence capture')
        await snapshot(self,'before_verifier')
        result=await verify(self,*args,**kwargs)
        await snapshot(self,'after_verifier')
        return result
    rollout_class.execute=captured_execute
    rollout_class.verify=captured_verify
    rollout_class._notification_capture_installed=True
