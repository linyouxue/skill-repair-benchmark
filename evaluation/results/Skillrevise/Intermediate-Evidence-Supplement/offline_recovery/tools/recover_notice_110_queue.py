"""Conservative serial recovery of 110 obligations. No LLM calls or score replacement."""
import ast,hashlib,json,os,re,shlex,shutil,subprocess,sys,time,xml.etree.ElementTree as ET
from pathlib import Path
from benchflow._utils.task_authoring import task_digest
from notification_artifact_capture import SNAPSHOT
D=Path('/mnt/d/project/skillrevise-handoff-experiments');E=D/'results/Intermediate-Evidence-Supplement'
attempt=sys.argv[1] if len(sys.argv)>1 else 'r1';assert re.fullmatch(r'r\d+',attempt)
OUT=D/('runs/notice-110-recovery-20261215-'+attempt);OUT.mkdir(parents=True,exist_ok=True)
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
def save(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
source_rows=read(D/'.cache/delivery-review/scan.private.json');by_source={sha(r['source'].encode()):r for r in source_rows}
doc=read(E/'delivery_index.json');by_id={r['run']:r for r in doc['runs'] if r['block']!='Archive'}
done={r['run'] for r in read(E/'regeneration_index.json')}|{r['original_run'] for r in read(E/'control_dialogue_reexecution.json')}
for label in ['r2','r3']:
 done|={r['source_run'] for r in read(D/('runs/notice-program-replay-20261215-'+label)/'index.json') if r['stage']=='independent_validation_completed'}
todo=[dict(**r,kind='delivery') for r in read(E/'remaining_review.json') if r['run'] not in done]
todo += [dict(run=r['run'],block=by_id[r['run']]['block'],condition=by_id[r['run']]['condition'],kind='original_score') for r in read(E/'scoring_provenance_limits.json')]
assert len(todo)==110 and len({r['run'] for r in todo})==110
if attempt!='r1':
 previous=read(D/'runs/notice-110-recovery-20261215-r1/index.json')
 retained={r['run'] for r in previous if r['state']=='historical_program_attempts_completed' and any(p['returncode']==0 for p in r.get('program_attempts',[])) and r.get('changed_files')}
 if attempt not in ['r1','r2']:
  audit=D/'docs/audits/notice110_zero_delivery_review.json'
  if audit.exists():retained|={r['run'] for r in read(audit)['runs'] if r.get('verdict')=='confirmed_original_no_delivery'}
  prior=read(D/'runs/notice-110-recovery-20261215-r2/index.json')
  retained|={r['run'] for r in prior if r['state']=='patches_applied_to_pinned_image_project'}
  if attempt not in ['r1','r2','r3']:
   for phase in ['r2','r3']:
    prior=read(D/('runs/notice-110-recovery-20261215-'+phase+'/index.json'))
    retained|={r['run'] for r in prior if r['state']=='patches_applied_to_pinned_image_project' or r['state']=='historical_program_attempts_completed' and any(p['returncode']==0 for p in r.get('program_attempts',[])) and r.get('changed_files')}
 todo=[r for r in todo if r['kind']=='delivery' and r['run'] not in retained]
todo.sort(key=lambda r:(r['kind']=='original_score',r.get('reward')!=1,r.get('reward')==0,r['block'],r['run']))
routes={r['run_id']:r for r in read(Path('runs/notification-completion-20261214/replay_routes.json'))}
plan=dict(count=110,model_calls=0,policy='Original sources immutable; new artifacts independent; one attempt per program plan, no score chasing.',tasks=todo)
plan['count']=len(todo)
if (OUT/'plan.json').exists():assert read(OUT/'plan.json')==plan
else:save(OUT/'plan.json',plan)
def docker(*args,**kw):return subprocess.run(['docker',*args],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=kw.pop('timeout',90),**kw)
def call(*args,**kw):
 p=docker(*args,**kw)
 if p.returncode:raise RuntimeError('Docker command failed: '+p.stderr.decode(errors='replace')[-900:])
 return p.stdout
def safe_path(p):return p.startswith(('/app/','/root/','/workspace/','/output/','/outputs/','/tmp/','/home/travis/build/failed/')) and '..' not in Path(p).parts and not any(x in Path(p).parts for x in ['.ssh','.config','.git'])
python_bins={}
def snapshot(name,folder,phase):
 cfg=dict(base='/tmp/notice-recovery-capture',phase=phase,roots=['/app','/root','/output','/outputs','/workspace','/home/travis/build/failed'])
 call('exec','-i',name,python_bins[name],'-',json.dumps(cfg),input=SNAPSHOT.encode(),timeout=120)
 for n in [phase+'.json']+(['baseline_files.json'] if phase=='baseline' else [phase+'.tar.gz']):call('cp',name+':'+cfg['base']+'/'+n,str(folder/n))
def programs(r,src):
 acp={t:o for i,t,o in src.get('acp',[]) if t};available={};index=E/r.get('editor_recovery',{}).get('index','__missing')
 if index.is_file():
  x=read(index)
  if x['unresolved']:raise RuntimeError('Ambiguous editor reconstruction; source retained')
  available={f['original_path']:f for f in x['files'] if safe_path(f['original_path'])}
 launches=[];blocks=[]
 for line,tid,tool,args in src.get('tools',[]):
  if tool!='terminal' or 'Exit code: 0' not in acp.get(tid,''):continue
  cmd=args.get('command','')
  if not isinstance(cmd,str):continue
  # Never execute hidden-scoring reads, shell pipelines or arbitrary historical shell.
  if re.search(r'/verifier|/oracle|ground_truth|reward\.txt',cmd):continue
  m=re.fullmatch(r"[^\n]*python(?:3(?:\.\d+)?)?\s+-?\s*<<\s*['\"]?(\w+)['\"]?[^\n]*\n(.*?)\n\1\s*",cmd,re.S)
  if m:
   code=m[2]+'\n'
   if not re.search(r'json\.dump|write_text|write_bytes|to_csv|to_excel|savefig|open\([^\n]+[\"\'](?:w|a|wb)[\"\']',code):continue
   ast.parse(code);blocks.append(dict(line=line,call_id=tid,body=code));continue
  m=re.search(r'(?:^|&&)\s*(?:timeout\s+\d+\s+)?((?:[^\s]*/)?python(?:3(?:\.\d+)?)?)\s+([^\s;&|<>]+\.py)([^\n;&|<>]*)',cmd)
  if not m:continue
  try:parts=shlex.split(m[1]+' '+m[2]+m[3])
  except ValueError:continue
  # Drop trailing shell redirect descriptor, not a Python argument.
  if parts and parts[-1]=='2':parts=parts[:-1]
  path=parts[1].strip('"\'')
  if not path.startswith('/'):
   matches=[p for p in available if Path(p).name==path]
   if len(matches)==1:path=matches[0];parts[1]=path
  if path not in available or not path.endswith('.py') or any('$' in v or '`' in v or '<' in v or '>' in v for v in parts):continue
  if re.search(r'(?:^|/)(?:validate|check|inspect|debug|test)[^/]*\.py$',path,re.I):continue
  launches.append(dict(line=line,call_id=tid,argv=['python3',*parts[1:]]))
 # A single latest explicit entrypoint is preferable; otherwise replay successful write-blocks in order.
 return available,([launches[-1]] if launches else blocks)
reports=[]
for number,item in enumerate(todo,1):
 r=by_id[item['run']];key=sha((r['block']+'|'+r['run']).encode())[:20];folder=OUT/key;folder.mkdir(exist_ok=True)
 receipt=folder/'receipt.json'
 if receipt.exists():reports.append(read(receipt));continue
 if shutil.disk_usage(D).free<15*1024**3:
  save(OUT/'queue_status.json',dict(state='paused_for_D_space',next_run=r['run'],completed=len(reports),minimum_free_GiB=15));print('PAUSED D space',flush=True);break
 rec=dict(number=number,run=r['run'],block=r['block'],condition=r['condition'],kind=item['kind'],model_calls=0,state='checking',original_outcome=r['outcome'],start=time.time())
 print('START',number,'/',len(todo),r['run'],flush=True)
 name='notice110-'+key;created=False;captured=False
 try:
  src=by_source[r['source_key']]
  if item['kind']=='original_score':
   # Search only exact same-run files. New scores cannot repair missing original scores.
   root=Path(src['source']);found=[]
   for p in root.rglob('*'):
    if p.is_file() and not p.is_symlink() and p.name in ['ctrf.json','accuracy.json','reward.txt','test-stdout.txt','pytest_output.txt']:
     found.append(dict(path=str(p),sha256=sha(p.read_bytes()),bytes=p.stat().st_size))
   rec.update(state='same_run_original_score_located' if found else 'blocked_missing_original_evidence',original_score_files=found,reason='No historical score fabricated; imported baseline or unfinished original verifier.')
   continue
  routes={r['run_id']:r for r in read(Path('runs/notification-completion-20261214/replay_routes.json'))}
  route=routes.get(r['run'],{}).get('route');assert route,'Exact task/image route unavailable'
  task=Path(route['tasks_root'])/src['task'];request=read(Path(src['source'])/'executor_request.json')
  assert task_digest(task)==request['task_digest'],'Saved task changed'
  image=route['image_id'];call('image','inspect',image)
  patch_files=[f for f in r['files'] if f['kind']=='patch' and '/diffs/' in f['path']]
  available,work=programs(r,src)
  if not work and not patch_files and not available:raise RuntimeError('No complete supported program or recoverable editor files; do not execute guessed commands')
  save(folder/'source_plan.json',dict(source=src['source'],image_id=image,task_digest=request['task_digest'],editor_files=available,programs=work,patches=patch_files))
  deps=D/'.cache/dialogue-offline-pytest'
  name='notice110-'+attempt+'-'+key
  call('create','--name',name,'--network','none','--cap-drop','ALL','--security-opt','no-new-privileges','--memory','1g','--cpus','1','--pids-limit','128','-v',str(deps)+':/deps:ro','-v','benchflow-openhands-runtime-v2-glibc231:/opt/benchflow/openhands-runtime:ro','-e','PYTHONDONTWRITEBYTECODE=1','--entrypoint','/bin/sh',image,'-c','sleep 3600');created=True
  call('start',name)
  python_bins[name]='python3' if docker('exec',name,'python3','--version').returncode==0 else '/opt/benchflow/openhands-runtime/python/cpython-3.12.14-linux-x86_64-gnu/bin/python3'
  call('exec',name,python_bins[name],'--version');snapshot(name,folder,'baseline')
  program_env=[]
  if any('pypdf' in step.get('body','') for step in work) and docker('exec',name,python_bins[name],'-c','import pypdf').returncode:
   assert (deps/'pypdf').exists(),'pypdf absent in both image and local pure cache'
   program_env=['-e','PYTHONPATH=/deps'];rec['runtime_adaptation']='pypdf missing in original base image; local cached pure module supplied only for independent program reexecution'
  if patch_files:
   project_suffix=patch_files[0]['path'].split('/diffs/')[1].rsplit('/',1)[0]
   paths=[v.get('path','') for j,t,k,v in src.get('tools',[]) if k=='file_editor' and '/'+project_suffix+'/' in v.get('path','')]
   assert paths,'Exact project path not recovered'
   project=paths[0].split('/'+project_suffix+'/')[0]+'/'+project_suffix;assert safe_path(project+'/x')
   rec['base_commit']=call('exec','-w',project,name,'git','rev-parse','HEAD').decode().strip()
   rec['patches']=[];parts=[]
   for i,f in enumerate(sorted(patch_files,key=lambda f:f['path'])):
    p=Path(src['source'])/f['path'];assert sha(p.read_bytes())==f['sha256']
    raw=p.read_text()
    pattern=r'(?m)(?=^diff --git )' if raw.startswith('diff --git ') else r'(?m)(?=^--- a/)'
    for block in re.split(pattern,raw):
     if not block.strip():continue
     match=re.search(r'(?m)^\+\+\+ b/([^\t\n]+)',block);assert match,'Unsupported patch path'
     relative=match[1];assert '..' not in Path(relative).parts and not relative.startswith('/') and '.git' not in Path(relative).parts
     parts.append((relative,block,f['path']))
    rec['patches'].append(dict(path=f['path'],sha256=f['sha256']))
   rec['patch_application']=[];backups={}
   for i,(relative,block,origin) in enumerate(parts):
    destination=project+'/'+relative
    if relative not in backups:
     backup='/tmp/notice-original-'+sha(relative.encode())[:16]
     exists=docker('exec',name,'test','-f',destination).returncode==0
     if exists:call('exec',name,'cp',destination,backup)
     backups[relative]=backup if exists else None
    file=folder/f'patch-block-{i}.diff';file.write_text(block);target='/tmp/notice-patch-block.diff'
    call('cp',str(file),name+':'+target)
    mode='incremental'
    if docker('exec','-w',project,name,'git','apply','--check',target).returncode:
     assert backups[relative],'Cannot safely infer original missing-file state'
     call('exec',name,'cp',backups[relative],destination)
     call('exec','-w',project,name,'git','apply','--check',target);mode='cumulative_against_original_file'
    call('exec','-w',project,name,'git','apply',target)
    rec['patch_application'].append(dict(file=relative,source=origin,mode=mode,block_sha256=sha(block.encode())))
   rec['state']='patches_applied_to_pinned_image_project'
  else:
   for path,f in available.items():
    p=E/f['output'];assert sha(p.read_bytes())==f['sha256'];call('exec',name,'mkdir','-p',str(Path(path).parent));call('cp',str(p),name+':'+path)
   rec['program_attempts']=[];budget=time.monotonic()
   for i,step in enumerate(work):
    if shutil.disk_usage(D).free<10*1024**3:raise RuntimeError('D safety reserve reached')
    if time.monotonic()-budget>300:raise TimeoutError('Per-record program budget exhausted')
    if 'body' in step:
     p=folder/('program-'+str(i)+'.py');p.write_text(step['body']);call('cp',str(p),name+':/tmp/notice-program.py');argv=['python3','/tmp/notice-program.py']
    else:argv=step['argv']
    argv[0]=python_bins[name]
    try:p=docker('exec',*program_env,name,*argv,timeout=90);rc=p.returncode;out=p.stdout;err=p.stderr
    except subprocess.TimeoutExpired as e:
     rc=None;out=e.stdout or b'';err=e.stderr or b''
     call('stop','-t','2',name);call('start',name)
    (folder/f'program-{i}.stdout').write_bytes(out);(folder/f'program-{i}.stderr').write_bytes(err)
    rec['program_attempts'].append(dict(source_line=step['line'],call_id=step['call_id'],returncode=rc,stderr_sha256=sha(err)))
   rec['state']='historical_program_attempts_completed' if work else 'editor_states_materialized_independent_snapshot'
  snapshot(name,folder,'before_verifier');captured=True
  if (task/'verifier/test_outputs.py').is_file():
   call('cp',str(task/'verifier'),name+':/verifier')
   p=docker('exec','-e','PYTHONPATH=/deps','-e','PYTEST_DISABLE_PLUGIN_AUTOLOAD=1','-w','/tmp',name,python_bins[name],'-m','pytest','/verifier','--junitxml=/tmp/notice-junit.xml','-p','no:cacheprovider','-rA','-v',timeout=180)
   (folder/'verifier.stdout').write_bytes(p.stdout);(folder/'verifier.stderr').write_bytes(p.stderr);rec['verifier_returncode']=p.returncode
   if p.returncode in (0,1):
    call('cp',name+':/tmp/notice-junit.xml',str(folder/'replay-junit.xml'))
    tests=list(ET.parse(folder/'replay-junit.xml').getroot().iter('testcase'))
    rec.update(new_test_total=len(tests),new_passed=sum(not any(n.tag in ['failure','error','skipped'] for n in t) for t in tests),new_verifier_scope='Frozen assertions with cached pytest8.4.1, no canonical install shell; independent verification, not historical score')
   else:rec['verifier_limit']='Dependency/collection error, not a trustworthy score'
  snapshot(name,folder,'after_verifier')
  rec['changed_files']=read(folder/'before_verifier.json')['changed'];rec['capture_limits']=read(folder/'before_verifier.json')['skipped']
  rec['scope']='Independent recovery/reexecution, not certified original scored bytes or new model rollout'
 except Exception as e:
  rec.update(state='blocked_or_partial',error=type(e).__name__+': '+str(e))
  if created and not captured:
   try:snapshot(name,folder,'interrupted_program');captured=True
   except Exception:pass
 finally:
  if created:
   docker('stop','-t','2',name,timeout=15)
   if captured:docker('rm',name,timeout=15)
   else:rec['retained_stopped_container']=name
  rec['end']=time.time();save(receipt,rec);reports.append(rec);save(OUT/'index.json',reports)
  print('END',number,rec['state'],flush=True)
else:save(OUT/'queue_status.json',dict(state='queue_ended',processed=len(reports),model_calls=0))
print('QUEUE PROCESSED',len(reports),'records; see receipts, not aggregate completion claim',flush=True)
