"""Serial, network-off, bounded saved-program replay. Never changes historical scores."""
import ast,hashlib,json,os,re,shlex,shutil,subprocess,sys,time,xml.etree.ElementTree as ET
import yaml
from pathlib import Path
from benchflow._utils.task_authoring import task_digest
from notification_artifact_capture import SNAPSHOT
D=Path('/mnt/d/project/skillrevise-handoff-experiments');E=D/'results/Intermediate-Evidence-Supplement';O=D/'runs/remaining26-reexecution-20261216-r1'
executed_source=Path(__file__).read_bytes()
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
save=lambda p,x:p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
sources={sha(s['source'].encode()):s for s in read(D/'.cache/delivery-review/scan.private.json')}
plans=read(O/'private_plan.json')
attempt=next((a.split('=',1)[1] for a in sys.argv[1:] if a.startswith('--attempt=')),'r1')
assert re.fullmatch(r'r\d+',attempt)
suffix_args=[a for a in sys.argv[1:] if not a.startswith('--attempt=')]
program_root=O/('programs' if attempt=='r1' else 'programs-'+attempt)
extra=read(O/'additional_routes.json') if (O/'additional_routes.json').exists() else []
if isinstance(extra,dict):extra=extra.get('records',extra.get('routes',[]))
extra={r.get('run',r.get('run_id')):r for r in extra}
adapted=read(O/'additional_adapted_routes.json') if (O/'additional_adapted_routes.json').exists() else []
adapted={r['run']:r for r in adapted}
materialized=read(O/'materialized_runtime_routes.json') if (O/'materialized_runtime_routes.json').exists() else []
materialized={r['run']:r for r in materialized}
fixed={
 'manufacturing-equipment-maintenance':('/app',['/app/solve_reflow.py'],120),
 'dialogue-parser':('/app',['/app/solution.py'],60),
 'adaptive-cruise-control':('/root',['/root/simulation.py'],120),
 'paratransit-routing':('/root',['/root/solve.py','600'],660),
 'tictoc-unnecessary-abort-detection':('/root',['/root/classify.py'],120),
 'energy-unit-commitment':('/root',['/root/solve_uc.py'],960),
 'drone-planning-control':('/root',['/root/drone_pipeline.py'],300),
 'lab-unit-harmonization':('/root',['/root/harmonize.py'],120),
 'energy-ac-optimal-power-flow':('/root',['/root/solve_acopf.py'],300),
 'pptx-reference-formatting':('/root',['/root/process.py'],120),
 'bike-rebalance':('/root',['/root/solve.py'],750),
 'quantum-numerical-simulation':('/root',['/root/dicke_wigner.py'],300),
}
inline_lines={'de68f2a83509':[5], 'a6ee3a581903':None,'abaeb9550553':None,'866cb9624df6':None,'a69c05885b5d':None}
def docker(*args,**kw):return subprocess.run(['docker',*args],capture_output=True,timeout=kw.pop('timeout',90),**kw)
def call(*args,**kw):
 p=docker(*args,**kw)
 if p.returncode:raise RuntimeError('Docker '+args[0]+': '+p.stderr.decode(errors='replace')[-700:])
 return p.stdout
def execute(name,args,folder,label,timeout):
 with (folder/(label+'.stdout')).open('wb') as out,(folder/(label+'.stderr')).open('wb') as err:
  p=subprocess.Popen(['docker','exec',*args],stdout=out,stderr=err);start=time.monotonic()
  while p.poll() is None:
   reason=None
   if shutil.disk_usage(D).free<10*1024**3:reason='D disk10GiB reserve'
   if time.monotonic()-start>timeout:reason='fixed program time budget'
   if reason:
    docker('stop','-t','1',name,timeout=15);p.wait(timeout=15)
    return dict(returncode=p.returncode,stopped=reason,elapsed=time.monotonic()-start)
   time.sleep(1)
 return dict(returncode=p.returncode,elapsed=time.monotonic()-start)

records=[]
for plan in plans:
 if plan['action_class']!='saved_program_build_or_verifier':continue
 if suffix_args and plan['run'][-12:] not in suffix_args:continue
 folder=program_root/plan['run'];folder.mkdir(parents=True,exist_ok=True)
 if (folder/'receipt.json').exists():print('RETAIN',plan['run'],flush=True);continue
 (folder/'executed_queue_source.py').write_bytes(executed_source)
 rec=dict(source_run=plan['run'],task=plan['task'],block=plan['block'],kind='independent_saved_program_reexecution',model_calls=0,original_outcome=plan['source_outcome'],old_score_not_replaced=True,start=time.time(),state='preflight')
 name='remaining26-'+attempt+'-'+plan['run'][-12:];created=False;captured=False;py='python3'
 print('START',plan['run'],flush=True)
 try:
  if shutil.disk_usage(D).free<11*1024**3:raise RuntimeError('Bounded offline replay start needs11GiB D free; retain10GiB stop reserve')
  src=sources[plan['source_key']];req=read(Path(plan['source'])/'executor_request.json');route=plan['route'] or extra.get(plan['run'],{}).get('route')
  adaptation=None
  if not route and adapted.get(plan['run'],{}).get('route'):
   adaptation=adapted[plan['run']];route=adaptation['route'];rec['environment_adaptation']=adaptation
  if not route and materialized.get(plan['run'],{}).get('route'):
   adaptation=materialized[plan['run']];route=adaptation['route'];rec['environment_adaptation']=adaptation
  assert route,'Exact or explicitly adapted task/image route unresolved'
  task=Path(route['tasks_root'])/plan['task'];assert task_digest(task)==(adaptation['task_digest_current'] if adaptation else req['task_digest']),'Frozen task digest differs'
  image=route['image_id'];call('image','inspect',image)
  rec.update(image_id=image,task_digest=req['task_digest'],task_root=str(task),network='none',resource_policy='Serial existing-image replay, no download/install,1GiB memory,128MiB tmpfs,11GiB start/10GiB continuous stop D reserve. Heavy builds/models require15GiB separately.')
  if plan['task'] in ['fix-druid-loophole-cve','simpo-code-reproduction']:
   if shutil.disk_usage(D).free<15*1024**3:raise RuntimeError('Heavy build/environment setup deferred: D disk below15GiB start reserve')
   raise RuntimeError('Needs separately reviewed fixed build/environment command plan; no guessed shell execution')
  state={};operations=[]
  for line,tid,tool,arg in src['tools']:
   if tool!='file_editor':continue
   path=arg.get('path','');cmd=arg.get('command')
   if not path.startswith(('/app/','/root/')) or '..' in Path(path).parts:continue
   if cmd=='create':state[path]=arg['file_text']
   elif cmd=='str_replace' and path in state:
    old=arg['old_str']
    if state[path].count(old)!=1:continue
    state[path]=state[path].replace(old,arg['new_str'])
  # Prefer explicitly indexed final editor state when available.
  if plan.get('editor_recovery'):
   for f in read(E/plan['editor_recovery']['index'])['files']:
    if f['original_path'].startswith(('/app/','/root/')):
     b=(E/f['output']).read_bytes();assert sha(b)==f['sha256'];state[f['original_path']]=b.decode()
  assert not any('***REDACTED***' in v for v in state.values()),'Redacted executable source'
  steps=[];cwd='/root';budget=300
  if plan['task'] in fixed:
   cwd,args,budget=fixed[plan['task']];assert args[0] in state,'Missing complete fixed entrypoint';steps=[dict(argv=args)]
   if plan['task']=='adaptive-cruise-control':
    assert '/root/tune.py' in state;steps.insert(0,dict(argv=['/root/tune.py']));budget=660
  elif plan['run'].endswith('c89c3d6086d3'):
   cwd='/app/workspace';budget=300
   assert '/app/workspace/ocr_run.py' in state and '/app/workspace/parse_receipts_v2.py' in state
   # Original recorded mv v2 -> canonical parser, then later literal edits.
   moved=state['/app/workspace/parse_receipts_v2.py'];after=False
   for line,tid,tool,arg in src['tools']:
    if tool=='terminal' and arg.get('command','').startswith('mv /app/workspace/parse_receipts_v2.py /app/workspace/parse_receipts.py'):after=True
    elif after and tool=='file_editor' and arg.get('path')=='/app/workspace/parse_receipts.py' and arg.get('command')=='str_replace':
     assert moved.count(arg['old_str'])==1;moved=moved.replace(arg['old_str'],arg['new_str'])
   state['/app/workspace/parse_receipts.py']=moved
   steps=[dict(argv=['/app/workspace/ocr_run.py']),dict(argv=['/app/workspace/parse_receipts.py'])]
  elif plan['run'].endswith('a6ee3a581903') and (O/'codebook_verified_program.json').exists():
   proof=read(O/'codebook_verified_program.json');selected=proof['selected'];code=Path(selected['path']).read_text()
   assert selected['final_returncode']==0 and sha(code.encode())==selected['source_sha256'];ast.parse(code)
   cwd='/app';budget=600;steps=[dict(body=code,line=selected['line'],call_id=selected['call_id'])]
   rec['historical_program_completion_evidence']='codebook_verified_program.json';rec['historical_failed_blocks_not_reexecuted']=True
  elif plan['run'][-12:] in inline_lines:
   cwd='/app/workspace' if plan['task']=='jpg-ocr-stat' else '/root';selected=inline_lines[plan['run'][-12:]]
   if adaptation and adaptation.get('working_directory'):cwd=adaptation['working_directory']
   for c in plan['commands']:
    if selected is not None and c['line'] not in selected:continue
    for code in c['python_sources']:
     if selected is None and not re.search(r'json\.dump|write_text|write_bytes|\.save\(|to_csv|to_excel|open\([^\n]+[\"\'](?:w|a|wb)[\"\']',code):continue
     assert '***REDACTED***' not in code and not re.search('/verifier|/oracle|ground_truth|reward.txt',code)
     ast.parse(code);steps.append(dict(body=code,line=c['line'],call_id=c['call_id']))
   assert steps,'No complete write program selected'
  else:raise RuntimeError('No reviewed saved entrypoint')
  (folder/'sources').mkdir(exist_ok=True)
  source_files=[]
  for i,(path,text) in enumerate(state.items()):
   if Path(path).name=='AGENTS.md':continue
   assert not any(s in Path(path).parts for s in ['.ssh','.config','.git'])
   p=folder/'sources'/f'{i:03d}-{Path(path).name}';p.write_text(text);source_files.append(dict(original_path=path,path=str(p.relative_to(folder)),sha256=sha(p.read_bytes())))
  for i,step in enumerate(steps):
   if 'body' in step:
    p=folder/'sources'/f'inline-{i:03d}.py';p.write_text(step.pop('body'));step['argv']=['/var/tmp/replay-inline-'+str(i)+'.py'];step['host_source']=str(p);step['sha256']=sha(p.read_bytes())
  save(folder/'execution_plan.json',dict(source_files=source_files,steps=steps,cwd=cwd,policy='Fixed saved source only; no access to hidden tests in program phase.'))
  deps=D/'.cache/dialogue-offline-pytest'
  provision=O/'dependency_provisioning.json';extra_mount=[];dependency_path='/deps'
  if provision.exists() and read(provision)['state']=='ready':
   info=read(provision);extra_mount=['-v',info['target']+':/replay-deps:ro'];dependency_path='/replay-deps:/deps';rec['independent_runtime_dependencies']=info
  if (O/'extra_dependency_configuration.json').exists():
   extra_cfg=read(O/'extra_dependency_configuration.json');extra_mount+=extra_cfg.get('docker_mount_args',[]);dependency_path=':'.join(extra_cfg.get('python_paths',[])+[dependency_path]);rec['extra_dependencies']=extra_cfg
  memory='1g';cpus='1'
  if plan['task']=='energy-unit-commitment':
   available=int(next(l.split()[1] for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable:')))*1024
   assert available>=5*1024**3,'Need5GiB available RAM before4GiB UC container; avoid host pressure'
   memory='4g';cpus='2';rec['memory_adaptation']='Previous1GiB return137; now4GiB RAM with no swap,2 CPUs; source unchanged'
  rec['container_resources']=dict(memory=memory,cpus=cpus,swap='disabled')
  call('create','--pull=never','--name',name,'--network','none','--cap-drop','ALL','--security-opt','no-new-privileges','--memory',memory,'--memory-swap',memory,'--cpus',cpus,'--pids-limit','128','--tmpfs','/tmp:rw,nosuid,nodev,size=128m','-v',str(deps)+':/deps:ro',*extra_mount,'-v','benchflow-openhands-runtime-v2-glibc231:/opt/benchflow/openhands-runtime:ro','-e','PYTHONDONTWRITEBYTECODE=1','--entrypoint','/bin/sh',image,'-c','sleep 7200');created=True;call('start',name)
  if extra_mount or docker('exec',name,'python3','--version').returncode:py='/opt/benchflow/openhands-runtime/python/cpython-3.12.14-linux-x86_64-gnu/bin/python3'
  roots=['/app','/root','/output','/outputs','/workspace'];cap='/var/tmp/remaining26-capture'
  def snapshot(phase):
   cfg=dict(base=cap,phase=phase,roots=roots);call('exec','-i',name,py,'-',json.dumps(cfg),input=SNAPSHOT.encode(),timeout=180)
   for n in [phase+'.json']+(['baseline_files.json'] if phase=='baseline' else [phase+'.tar.gz']):call('cp',name+':'+cap+'/'+n,str(folder/n),timeout=120)
  snapshot('baseline')
  if adaptation and adaptation.get('input_mappings'):
   rec['materialized_input_files']=[]
   for f in adaptation['input_mappings']:
    assert sha(Path(f['source']).read_bytes())==f['sha256']
    destination=f['destination'];assert destination.startswith(('/app/','/root/')) and '..' not in Path(destination).parts
    call('exec',name,'mkdir','-p',str(Path(destination).parent));call('cp',f['source'],name+':'+destination)
    observed=call('exec',name,py,'-c','import pathlib,hashlib,sys;print(hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest())',destination).decode().strip();assert observed==f['sha256']
    rec['materialized_input_files'].append(f)
  saved_skills=Path(plan['source'])/'inputs/skills'
  if saved_skills.is_dir():
   call('exec',name,'mkdir','-p','/skills');call('cp',str(saved_skills)+'/.',name+':/skills')
   rec['saved_skill_dependency_files']={p.relative_to(saved_skills).as_posix():sha(p.read_bytes()) for p in saved_skills.rglob('*') if p.is_file()}
  for f in source_files:
   path=f['original_path'];call('exec',name,'mkdir','-p',str(Path(path).parent));call('cp',str(folder/f['path']),name+':'+path)
  for step in steps:
   if step.get('host_source'):call('cp',step['host_source'],name+':'+step['argv'][0])
  call('exec',name,'mkdir','-p',cwd)
  if plan['task']=='manufacturing-codebook-normalization':call('exec',name,'mkdir','-p','/app/output')
  # Pure cached modules are explicit independent-runtime adaptations, not old dependency identity.
  env=['-e','PYTHONPATH='+dependency_path,'-e','PYTEST_DISABLE_PLUGIN_AUTOLOAD=1','-e','OPENBLAS_NUM_THREADS=1','-e','OMP_NUM_THREADS=1']
  rec['program_attempts']=[];started=time.monotonic()
  for i,step in enumerate(steps):
   if time.monotonic()-started>budget:raise TimeoutError('Total fixed replay budget')
   result=execute(name,[*env,'-w',cwd,name,py,*step['argv']],folder,f'program-{i:03d}',max(1,budget-(time.monotonic()-started)))
   rec['program_attempts'].append(dict(**result,argv=step['argv'],source_line=step.get('line'),call_id=step.get('call_id')))
   if result.get('stopped'):
    call('start',name);break
   if result['returncode']:break
  snapshot('before_verifier');captured=True
  changed=read(folder/'before_verifier.json')['changed'];rec['changed_files']=changed
  if (task/'verifier/test_outputs.py').exists():
   call('cp',str(task/'verifier'),name+':/verifier')
   task_text=(task/'task.md').read_text();front=task_text.split('---',2)[1];verifier_timeout=float(yaml.safe_load(front).get('verifier',{}).get('timeout_sec',300))
   rec['verifier_timeout_seconds']=verifier_timeout
   rec['verification_workdir']=cwd
   res=execute(name,[*env,'-w',cwd,name,py,'-m','pytest','/verifier','--junitxml=/tmp/replay-junit.xml','-p','no:cacheprovider','-rA','-v'],folder,'verifier',verifier_timeout)
   rec['verification']=res
   if res.get('stopped'):call('start',name)
   elif res['returncode'] in [0,1]:
    (folder/'replay-junit.xml').write_bytes(call('exec',name,'cat','/tmp/replay-junit.xml'))
    tests=list(ET.parse(folder/'replay-junit.xml').getroot().iter('testcase'));rec['verification'].update(tests=len(tests),passed=sum(not any(x.tag in ['failure','error','skipped'] for x in t) for t in tests),errors=sum(t.find('error') is not None for t in tests),skipped=sum(t.find('skipped') is not None for t in tests),scope='independent frozen assertions with cached pytest8.4.1, not historical score')
  snapshot('after_verifier')
  rec['state']='program_completed_with_captured_outputs' if all(a['returncode']==0 for a in rec['program_attempts']) else 'program_failed_with_captured_evidence'
 except Exception as ex:
  rec.update(state='blocked_or_partial',error=type(ex).__name__+': '+str(ex))
 finally:
  if created:
   if not captured:
    try:
     if docker('inspect','--format','{{.State.Running}}',name).stdout.strip()!=b'true':call('start',name)
     snapshot('interrupted');captured=True
    except Exception as ex:rec['capture_error']=str(ex)
   docker('stop','-t','1',name,timeout=15)
   if captured:docker('rm',name,timeout=15)
   else:rec['retained_stopped_container']=name
  rec['end']=time.time();save(folder/'receipt.json',rec);records.append(rec)
  all_records=[read(p) for p in O.glob('programs*/*/receipt.json')];save(O/'program_index.json',all_records)
  print('END',rec['state'],rec.get('error',''),flush=True)
print('QUEUE ENDED: see program_index.json, not a completion claim',flush=True)
if attempt=='r3':
 with (O/'paratransit_verifier_only.log').open('ab',buffering=0) as log:
  subprocess.run([sys.executable,'-B',str(D/'scripts/recheck_remaining26_saved_outputs.py')],stdout=log,stderr=subprocess.STDOUT,timeout=1800)
