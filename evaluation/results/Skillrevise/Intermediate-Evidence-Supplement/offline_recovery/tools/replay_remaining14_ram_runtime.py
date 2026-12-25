"""Run saved SimPO/QuTiP programs in a bounded RAM workspace, no new task image."""
import ast,hashlib,io,json,os,shutil,subprocess,sys,tarfile,time,xml.etree.ElementTree as ET
from pathlib import Path
import yaml
from benchflow._utils.task_authoring import task_digest
D=Path('/mnt/d/project/skillrevise-handoff-experiments');E=D/'results/Intermediate-Evidence-Supplement';O=D/'runs/remaining26-reexecution-20261216-r1'
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
mode=sys.argv[1];assert mode in ['simpo','quantum','audit']
suffix={'simpo':'e2ce77a2164b','quantum':'b331b3c999c6','audit':'abaeb9550553'}[mode]
attempt=next((a.split('=',1)[1] for a in sys.argv[2:] if a.startswith('--attempt=')),'r2');assert attempt in ['r1','r2','r3','r4','r5']
restore_from=next((a.split('=',1)[1] for a in sys.argv[2:] if a.startswith('--restore-from=')),None)
if restore_from:assert mode=='quantum' and restore_from in ['programs-ram-r3','programs-ram-r4']
plan=next(r for r in read(O/'private_plan.json') if r['run'].endswith(suffix));run=plan['run'];folder=O/('programs-ram-'+attempt)/run;folder.mkdir(parents=True,exist_ok=True)
if (folder/'receipt.json').exists():raise SystemExit('Existing attempt retained')
rec=dict(source_run=run,task=plan['task'],block=plan['block'],original_outcome=plan['source_outcome'],old_score_not_replaced=True,kind='independent_saved_program_reexecution_in_ram',model_calls=0,state='preflight',start=time.time())
name='remaining14-ram-'+attempt+'-'+mode;created=False;captured=False;py='/opt/benchflow/openhands-runtime/python/cpython-3.10.19-linux-x86_64-gnu/bin/python3.10'
offline=False
if mode=='audit':py='/opt/benchflow/openhands-runtime/python/cpython-3.12.14-linux-x86_64-gnu/bin/python3'
def call(*args,input=None,timeout=120):
 p=subprocess.run(['docker',*args],input=input,capture_output=True,timeout=timeout)
 if p.returncode:raise RuntimeError(p.stderr.decode(errors='replace')[-1000:])
 return p.stdout
def execute(args,label,timeout,env=True,cwd='/root'):
 prefix=['exec']
 if env:prefix+=['-e','PYTHONPATH=/root/.replay-deps:/deps','-e','OMP_NUM_THREADS=1','-e','OPENBLAS_NUM_THREADS=1','-e','HF_HOME=/root/.cache/huggingface','-e','HF_HUB_DISABLE_XET=1','-e','MPLCONFIGDIR=/root/.cache/matplotlib','-e','PYTEST_DISABLE_PLUGIN_AUTOLOAD=1']
 if offline:prefix+=['-e','HF_HUB_OFFLINE=1','-e','TRANSFORMERS_OFFLINE=1']
 prefix+=['-w',cwd,name]
 with (folder/(label+'.stdout')).open('wb') as out,(folder/(label+'.stderr')).open('wb') as err:
  p=subprocess.Popen(['docker',*prefix,*args],stdout=out,stderr=err);start=time.monotonic();stop=None
  while p.poll() is None:
   if time.monotonic()-start>timeout or shutil.disk_usage(D).free<10*1024**3:
    stop='fixed phase budget or D reserve';subprocess.run(['docker','stop','-t','1',name],capture_output=True,timeout=15);p.wait(timeout=15);break
   time.sleep(1)
 result=dict(returncode=p.returncode,elapsed=time.monotonic()-start)
 if stop:result['stopped']=stop
 return result
def put_bytes(path,raw):
 assert path.startswith(('/root/','/verifier/')) and '..' not in Path(path).parts
 call('exec','-i',name,py,'-c','import pathlib,sys;p=pathlib.Path(sys.argv[1]);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(sys.stdin.buffer.read())',path,input=raw)
def capture():
 paths=['/root/loss.npz','/root/python_info.txt','/root/SimPO'] if mode=='simpo' else ['/root/security_audit.csv','/root/trivy_report.json','/root/scanner_receipt.json'] if mode=='audit' else [f'/root/{i}.csv' for i in range(1,5)]
 script='''import pathlib,sys,tarfile,json,hashlib,io
paths=json.loads(sys.argv[1]);out=io.BytesIO()
with tarfile.open(fileobj=out,mode='w:gz') as archive:
 for name in paths:
  p=pathlib.Path(name)
  files=sorted(p.rglob('*')) if p.is_dir() else [p]
  for f in files:
   if not f.is_file() or f.is_symlink() or any(s in f.parts for s in ['.git','.venv','__pycache__']):continue
   assert f.stat().st_size<40*1024**2
   archive.add(str(f),arcname=str(f).lstrip('/'),recursive=False)
sys.stdout.buffer.write(out.getvalue())
'''
 raw=call('exec',name,py,'-c',script,json.dumps(paths),timeout=180);assert len(raw)<128*1024**2,'Evidence export exceeds128MiB; retain RAM workspace';(folder/'before_verifier.tar.gz').write_bytes(raw)
 changed={}
 with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
  for m in archive:
   b=archive.extractfile(m).read();changed['/'+m.name]=dict(sha256=sha(b),bytes=len(b))
 (folder/'before_verifier.json').write_text(json.dumps(dict(phase='before_verifier',changed=changed,scope='RAM-only saved program outputs, before grader/reference setup'),indent=2)+'\n');rec['changed_files']=changed
try:
 assert shutil.disk_usage(D).free>=11*1024**3,'D start reserve11GiB'
 available=int(next(l.split()[1] for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable:')))*1024
 assert available>=5*1024**3,'Need5GiB available RAM for4GiB RAM-only job, no swap'
 task=Path('/home/eraser/skillsbench-unified-overlay-gpt52fail39/tasks')/plan['task'];req=read(Path(plan['source'])/'executor_request.json');assert task_digest(task)==req['task_digest']
 image=call('image','inspect','--format','{{.Id}}','python:3.12-slim').decode().strip()
 rec.update(image_id=image,task_root=str(task),task_digest=req['task_digest'],interpreter=py,resource_policy='Existing image,4GiB RAM/no swap,2CPU;2GiB tmpfs workspace. No persistent image build, package cache, model weights or scratch written to C/D. Only small source/output/log evidence saved on D.',environment_adaptation='StandaloneCPython3.10.19 on existing read-only base; package pins recorded below. Independent reproduction, not historical container identity.')
 sources=folder/'sources';sources.mkdir(exist_ok=True)
 if mode=='simpo':
  repo=sources/'SimPO';shutil.copytree(task/'environment/SimPO',repo,ignore=shutil.ignore_patterns('.git','__pycache__','.venv'),dirs_exist_ok=True)
  scans=read(D/'.cache/delivery-review/scan.private.json');source=next(s for s in scans if sha(s['source'].encode())==plan['source_key']);observations={tid:text for _,tid,text in source['acp']};ops=[]
  for line,tid,tool,arg in source['tools']:
   path=arg.get('path','')
   if tool!='file_editor' or not path.startswith('/root/SimPO/') or arg.get('command') not in ['create','str_replace']:continue
   relative=Path(path).relative_to('/root/SimPO');assert '..' not in relative.parts and '.venv' not in relative.parts
   p=repo/relative;before=p.read_text() if p.exists() else '';observation=observations.get(tid,'')
   if '[An error occurred' in observation[:300] or 'No replacement was performed' in observation:ops.append(dict(line=line,call_id=tid,state='recorded_failed_edit_not_applied'));continue
   if arg['command']=='create':after=arg['file_text']
   else:assert before.count(arg['old_str'])==1,(path,line,'non-unique saved replacement');after=before.replace(arg['old_str'],arg['new_str'])
   assert '***REDACTED***' not in after;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(after);ops.append(dict(path=path,line=line,call_id=tid,before_sha256=sha(before.encode()),after_sha256=sha(after.encode())))
  rec['saved_literal_edit_operations']=ops
  requirements=['https://download.pytorch.org/whl/cpu/torch-2.2.2%2Bcpu-cp310-cp310-linux_x86_64.whl','transformers==4.44.2','trl==0.9.6','accelerate==0.29.2','numpy==1.26.4','datasets==2.18.0','peft==0.7.1','sentencepiece==0.2.0','rich==11.2.0','pyarrow==15.0.2','pandas==2.2.2']
 elif mode=='quantum':
  saved=next(f for f in plan['files'] if f.get('original_path')=='/root/dicke_wigner.py');code=(E/saved['path']).read_bytes();assert sha(code)==saved['sha256'];ast.parse(code.decode());(sources/'dicke_wigner.py').write_bytes(code)
  requirements=['qutip==4.7.6','numpy==1.26.4','scipy==1.12.0','matplotlib==3.8.4'];rec['dependency_note']='Use cp310 binary qutip4.7.6 because no cp312 wheel; scipy1.12 satisfies qutip scipy<1.13 resolver requirement; original numerical source unchanged.'
 else:
  command=next(c for c in plan['commands'] if c['line']==10);code=command['python_sources'][0];ast.parse(code);assert 'security_audit.csv' in code
  (sources/'saved_audit.py').write_text(code);rec['source_call_id']=command['call_id'];rec['source_line']=10
  inventory=read(O/'public_scanner_asset_inventory.json');assert inventory['state']=='metadata_ready';requirements=[];rec['public_scanner_assets']=inventory
 requirements+=['exceptiongroup==1.2.2','tomli==2.0.1'];rec['requirements']=requirements;(folder/'executed_queue_source.py').write_bytes(Path(__file__).read_bytes())
 deps=D/'.cache/dialogue-offline-pytest'
 call('create','--pull=never','--name',name,'--network','bridge','--read-only','--memory','4g','--memory-swap','4g','--cpus','2','--pids-limit','192','--cap-drop','ALL','--security-opt','no-new-privileges','--tmpfs','/root:rw,exec,nosuid,nodev,size=2048m','--tmpfs','/tmp:rw,nosuid,nodev,size=128m','--tmpfs','/verifier:rw,nosuid,nodev,size=64m','--tmpfs','/opt/reference:rw,nosuid,nodev,size=128m','-v',str(Path('/home/eraser/.local/bin/uv').resolve())+':/usr/local/bin/replay-uv:ro','-v',str(deps)+':/deps:ro','-v','benchflow-openhands-runtime-v2-glibc231:/opt/benchflow/openhands-runtime:ro','-e','PYTHONDONTWRITEBYTECODE=1','-e','TMPDIR=/root/.tmp','-e','UV_CACHE_DIR=/root/.uv-cache','--entrypoint','/bin/sh',image,'-c','sleep 14400');created=True;call('start',name)
 call('exec',name,py,'-c','from pathlib import Path;Path("/root/.tmp").mkdir();Path("/root/.cache").mkdir()')
 if requirements:
  rec['dependency_setup']=execute(['/usr/local/bin/replay-uv','pip','install','--python',py,'--target','/root/.replay-deps','--no-cache','--only-binary',':all:',*requirements],'dependency_install',1800,env=False)
  assert rec['dependency_setup']['returncode']==0,'RAM dependency installation failed; inspect log'
 if mode=='simpo':
  for p in sorted(repo.rglob('*')):
   if p.is_file():put_bytes('/root/SimPO/'+p.relative_to(repo).as_posix(),p.read_bytes())
  rec['public_fixture_preparation']=execute([py,'-c','from transformers import AutoTokenizer,AutoModelForCausalLM;AutoTokenizer.from_pretrained("sshleifer/tiny-gpt2");AutoModelForCausalLM.from_pretrained("sshleifer/tiny-gpt2");print("public tiny-gpt2 fixture cached before offline task")'],'fixture_setup',600)
  assert rec['public_fixture_preparation']['returncode']==0,'Public tiny model fixture unavailable'
  fixture_script='import pathlib,hashlib,json;root=pathlib.Path("/root/.cache/huggingface/hub/models--sshleifer--tiny-gpt2/snapshots");print(json.dumps([dict(path=str(p.relative_to(root)),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),bytes=p.stat().st_size) for p in root.glob("*/*") if p.is_file()],indent=2))'
  (folder/'public_fixture_inventory.json').write_bytes(call('exec',name,py,'-c',fixture_script))
 elif mode=='quantum':put_bytes('/root/dicke_wigner.py',(sources/'dicke_wigner.py').read_bytes())
 else:
  put_bytes('/root/scanner_assets.json',json.dumps(inventory).encode());put_bytes('/root/saved_audit.py',(sources/'saved_audit.py').read_bytes());put_bytes('/root/package-lock.json',(task/'environment/package-lock.json').read_bytes())
  setup='''import hashlib,json,pathlib,subprocess,tarfile,time,urllib.request,zipfile
root=pathlib.Path('/root');cfg=json.loads((root/'scanner_assets.json').read_text());receipts={}
for key in ['db','trivy']:
 meta=cfg[key];limit=meta['entry']['size'] if key=='db' else meta['bytes'];assert limit<128*1024**2
 path=root/('db.zip' if key=='db' else 'trivy.deb');h=hashlib.sha256();total=0
 req=urllib.request.Request(meta['url'],headers={'User-Agent':'SkillRevise-independent-reexecution/1.0'})
 with urllib.request.urlopen(req,timeout=120) as response,path.open('wb') as out:
  while True:
   chunk=response.read(1024**2)
   if not chunk:break
   total+=len(chunk);assert total<=limit;h.update(chunk);out.write(chunk)
 expected=meta['entry']['lfs']['oid'] if key=='db' else meta['sha256'];assert total==limit and h.hexdigest()==expected
 receipts[key]={'url':meta['url'],'sha256':h.hexdigest(),'bytes':total}
cache=root/'.cache/trivy';cache.mkdir(parents=True,exist_ok=True)
with zipfile.ZipFile(root/'db.zip') as archive:
 members=[dict(name=i.filename,bytes=i.file_size,compressed=i.compress_size) for i in archive.infolist()]
 print(json.dumps({'database_archive_members':members}),flush=True)
 # The fixed public DB exceeds the earlier speculative 700MiB ceiling.
 # Keep the 2GiB tmpfs and 4GiB/no-swap container caps unchanged.
 assert sum(i.file_size for i in archive.infolist())<1200*1024**2
 for item in archive.infolist():
  assert not item.filename.startswith('/') and '..' not in pathlib.Path(item.filename).parts
  archive.extract(item,cache)
proc=subprocess.Popen(['dpkg-deb','--fsys-tarfile',str(root/'trivy.deb')],stdout=subprocess.PIPE)
found=False
with tarfile.open(fileobj=proc.stdout,mode='r|') as archive:
 for member in archive:
  if member.name.lstrip('./')=='usr/bin/trivy':
   assert member.isfile() and member.size<200*1024**2;binary=root/'trivy';binary.write_bytes(archive.extractfile(member).read());binary.chmod(0o755);found=True
assert proc.wait()==0 and found
(root/'scanner_receipt.json').write_text(json.dumps(receipts,indent=2))
print('Verified task-specified fixed DB and independently pinned scanner ready in RAM')
'''
  put_bytes('/root/setup_scanner.py',setup.encode());rec['scanner_setup']=execute([py,'/root/setup_scanner.py'],'scanner_setup',1200);assert rec['scanner_setup']['returncode']==0,'Public scanner/database setup failed'
 call('network','disconnect','bridge',name);offline=True;rec['program_network']='none, disconnected after setup and before task execution'
 rec['network_inspection_before_program']=json.loads(call('inspect','--format','{{json .NetworkSettings.Networks}}',name));assert rec['network_inspection_before_program']=={},'Task phase still has network'
 freeze=call('exec','-e','PYTHONPATH=/root/.replay-deps',name,py,'-c','import importlib.metadata,sys;print(sys.version);print("---");print("\\n".join(sorted(d.metadata["Name"]+"=="+d.version for d in importlib.metadata.distributions())))').decode();(folder/'python_info.txt').write_text(freeze);put_bytes('/root/python_info.txt',freeze.encode())
 front=yaml.safe_load((task/'task.md').read_text().split('---',2)[1]);args=[py,'-m','unittest','unit_test.unit_test_1'] if mode=='simpo' else [py,'/root/saved_audit.py'] if mode=='audit' else [py,'/root/dicke_wigner.py'];cwd='/root/SimPO' if mode=='simpo' else '/root'
 if mode=='audit':
  rec['scanner_execution']=execute(['/root/trivy','fs','--scanners','vuln','--include-dev-deps','--offline-scan','--skip-db-update','--cache-dir','/root/.cache/trivy','--severity','HIGH,CRITICAL','--format','json','--output','/root/trivy_report.json','/root/package-lock.json'],'program-scanner',600);assert rec['scanner_execution']['returncode']==0,'Frozen-db scan failed before saved CSV transformation'
 if restore_from:
  origin=O/restore_from/run;archive=origin/'before_verifier.tar.gz';expected=read(origin/'before_verifier.json')['changed']
  with tarfile.open(archive) as source_archive:
   for m in source_archive:
    assert m.isfile() and m.name in ['root/1.csv','root/2.csv','root/3.csv','root/4.csv'];b=source_archive.extractfile(m).read();assert sha(b)==expected['/'+m.name]['sha256'];put_bytes('/'+m.name,b)
  os.link(archive,folder/'before_verifier.tar.gz');shutil.copyfile(origin/'before_verifier.json',folder/'before_verifier.json');rec.update(kind='independent_verifier_only_recheck',program_attempts=[],restored_from_attempt=str(origin),source_archive_sha256=sha(archive.read_bytes()),changed_files=expected);captured=True
 else:
  result=execute(args,'program-000',float(front['agent'].get('timeout_sec',1800)),cwd=cwd);rec['program_attempts']=[dict(**result,argv=args)];capture();captured=True
  assert result['returncode']==0,'Saved task program failed; captured partial outputs retained'
 # Hidden verifier and reference files are introduced only after the saved task exits.
 for p in (task/'verifier').rglob('*'):
  if p.is_file() and not p.is_symlink():put_bytes('/verifier/'+p.relative_to(task/'verifier').as_posix(),p.read_bytes())
 if mode=='quantum':
  reference=task/'environment/precompute_reference.py';put_bytes('/verifier/precompute_reference.py',reference.read_bytes());rec['reference_generator_sha256']=sha(reference.read_bytes());rec['verifier_reference_setup']=execute([py,'/verifier/precompute_reference.py'],'reference_setup',1800)
  assert rec['verifier_reference_setup']['returncode']==0,'Original verifier reference preparation failed'
 rec['verification_workdir']='/root';rec['verification']=execute([py,'-m','pytest','/verifier','--junitxml=/root/recheck.xml','-p','no:cacheprovider','-rA','-v'],'verifier',float(front['verifier']['timeout_sec']),cwd='/root')
 if rec['verification']['returncode'] in [0,1]:
  raw=call('exec',name,py,'-c','import pathlib,sys;sys.stdout.buffer.write(pathlib.Path("/root/recheck.xml").read_bytes())');(folder/'replay-junit.xml').write_bytes(raw);tests=list(ET.fromstring(raw).iter('testcase'));rec['verification'].update(tests=len(tests),passed=sum(not any(n.tag in ['failure','error','skipped'] for n in t) for t in tests),errors=sum(t.find('error') is not None for t in tests),skipped=sum(t.find('skipped') is not None for t in tests))
 rec['state']='independent_verifier_only_completed' if restore_from else 'program_completed_with_captured_outputs'
except Exception as e:rec.update(state='blocked_or_partial',error=type(e).__name__+': '+str(e))
finally:
 if created:
  if not captured:
   try:capture()
   except Exception as e:rec['capture_error']=str(e)
  if not captured and any(p.get('returncode')==0 for p in rec.get('program_attempts',[])):
   rec['retained_running_container']=name;rec['retention_reason']='Successful program output not exported; RAM workspace must not be stopped before recovery'
  else:
   subprocess.run(['docker','stop','-t','1',name],capture_output=True,timeout=15);subprocess.run(['docker','rm',name],capture_output=True,timeout=15)
 rec['end']=time.time();(folder/'receipt.json').write_text(json.dumps(rec,ensure_ascii=False,indent=2)+'\n');print(run,rec['state'],rec.get('error'),rec.get('verification'),flush=True)
