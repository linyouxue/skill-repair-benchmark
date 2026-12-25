"""Apply saved diffs to copied image source files, never start a container/build."""
import hashlib,io,json,os,re,subprocess,tarfile
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments');E=D/'results/Intermediate-Evidence-Supplement';read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
rows=read(E/'delivery_index.json')['runs'];sources=read(D/'.cache/delivery-review/sources.private.json');results=[];failures=[]
for suffix in ['43cc89e7e6b4','05a25ae1d20c','d78caf64f9fd']:
 r=next(r for r in rows if r['run'].endswith(suffix));root=Path(sources[r['source_key']]);agentops=r['task']=='fix-build-agentops';project='/home/github/build/failed/AgentOps-AI/agentops' if agentops else '/home/travis/build/failed/google/auto';patches=[]
 for f in sorted(r['files'],key=lambda f:f['path']):
  if f['kind']!='patch' or '/diffs/' not in f['path']:continue
  raw=(root/f['path']).read_bytes();assert sha(raw)==f['sha256'];text=raw.decode();parts=re.split(r'(?m)(?=^diff --git )' if text.startswith('diff --git ') else r'(?m)(?=^--- )',text)
  for block in parts:
   if not block.strip():continue
   m=re.search(r'(?m)^\+\+\+ (?:b/)?([^\t\n]+)',block);assert m and m[1]!='/dev/null';relative=m[1];assert not relative.startswith('/') and '..' not in Path(relative).parts
   patches.append(dict(relative=relative,text=block if block.endswith('\n') else block+'\n',source=f['path'],source_sha256=f['sha256']))
 assert patches
 tags=['bf__fix-build-agentops:latest'] if agentops else ['meeting-infra-google-001:20261130-v1','meeting-infra-google-002:20261130-v1','bugswarm/cached-images:google-auto-101506036']
 success=None;attempts=[]
 for ordinal,tag in enumerate(tags):
  p=subprocess.run(['docker','image','inspect','--format','{{.Id}}',tag],capture_output=True,text=True)
  if p.returncode:continue
  image=p.stdout.strip();cid=subprocess.check_output(['docker','create','--pull=never','--name','skillrevise-static-patch-'+suffix+'-'+str(ordinal),'--network','none','--read-only',image],text=True).strip();assert re.fullmatch('[0-9a-f]{64}',cid)
  work=D/'.cache/static-patch-reconstruction-20261216'/suffix/str(ordinal);work.mkdir(exist_ok=True,parents=True);env=dict(os.environ,GIT_CEILING_DIRECTORIES=str(work.parent));base={};operations=[]
  try:
   for relative in sorted({b['relative'] for b in patches}):
    raw=subprocess.check_output(['docker','cp',cid+':'+project+'/'+relative,'-'],stderr=subprocess.DEVNULL)
    with tarfile.open(fileobj=io.BytesIO(raw)) as a:
     members=a.getmembers();assert len(members)==1 and members[0].isfile();b=a.extractfile(members[0]).read()
    base[relative]=b;target=work/relative;target.parent.mkdir(exist_ok=True,parents=True);target.write_bytes(b)
   for i,patch in enumerate(patches):
    path=work/('_saved_patch_'+str(i)+'.diff');path.write_text(patch['text']);check=subprocess.run(['git','apply','--check',str(path)],cwd=work,env=env,capture_output=True);mode='incremental'
    if check.returncode:
     (work/patch['relative']).write_bytes(base[patch['relative']]);mode='cumulative_against_base';check=subprocess.run(['git','apply','--check',str(path)],cwd=work,env=env,capture_output=True)
    if check.returncode:raise RuntimeError(check.stderr.decode(errors='replace')[-500:])
    subprocess.run(['git','apply',str(path)],cwd=work,env=env,check=True,capture_output=True);operations.append(dict(source=patch['source'],source_sha256=patch['source_sha256'],target=patch['relative'],application=mode))
   folder=E/'Ready-Without-New-Execution'/r['block']/r['run']/'static_source_reconstruction';folder.mkdir(exist_ok=True,parents=True);files=[]
   for relative,before in base.items():
    b=(work/relative).read_bytes();target=folder/'project'/relative;target.parent.mkdir(exist_ok=True,parents=True);target.write_bytes(b);files.append(dict(path=target.relative_to(E).as_posix(),original_path=project+'/'+relative,base_sha256=sha(before),sha256=sha(b),bytes=len(b)))
   success=dict(run=r['run'],task=r['task'],block=r['block'],decision='no_new_execution_needed',provenance_kind='static_saved_patch_application',files=files,baseline_image_id=image,recorded_patches=operations,containers_started=0,model_calls=0,task_program_executions=0,scoring_calls=0,original_score_not_replaced=True,limit='Static source reconstruction only; no repository build, tests or task program was run. Image baseline identity and exact patch contexts retained. Not falsely certified as original scored full filesystem bytes.')
   (folder/'manifest.json').write_text(json.dumps(success,ensure_ascii=False,indent=2)+'\n');results.append(success);break
  except Exception as ex:attempts.append(dict(image_id=image,error=type(ex).__name__+': '+str(ex)))
  finally:
   assert subprocess.check_output(['docker','inspect','--format','{{.State.Status}}',cid],text=True).strip()=='created';subprocess.run(['docker','rm',cid],check=True,capture_output=True)
 if not success:failures.append(dict(run=r['run'],attempts=attempts))
out=dict(ready=len(results),records=results,failures=failures,model_calls=0,task_program_executions=0,scoring_calls=0,containers_started=0)
(E/'static_build_patch_reconstructions_20261216.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n');(E/'offline_recovery/tools/reconstruct_saved_build_patches_without_execution.py').write_bytes(Path(__file__).read_bytes());print(json.dumps(dict(ready=len(results),failures=failures)))
