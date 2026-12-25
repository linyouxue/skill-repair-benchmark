"""Verifier-only Druid replay on frozen JARs, with explicit bounded-memory adaptation."""
import difflib,hashlib,io,json,shutil,subprocess,sys,tarfile,time,xml.etree.ElementTree as ET
from pathlib import Path
from benchflow._utils.task_authoring import task_digest
D=Path('/mnt/d/project/skillrevise-handoff-experiments');O=D/'runs/remaining26-reexecution-20261216-r1'
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
suffix=sys.argv[1];assert suffix in ['808fe8194a52','15a45932e415']
plan=next(r for r in read(O/'private_plan.json') if r['run'].endswith(suffix));run=plan['run']
origin=O/('programs-druid-r4' if suffix=='808fe8194a52' else 'programs-druid-r5')/run
old=read(origin/'receipt.json');name=old['retained_container'];task=Path(plan['route']['tasks_root'])/plan['task']
attempt=next((a.split('=',1)[1] for a in sys.argv[2:] if a.startswith('--attempt=')),'r6');assert attempt in ['r6','r7','r8','r9','r10','r11']
folder=O/('programs-druid-service-'+attempt)/run;folder.mkdir(parents=True,exist_ok=True)
if (folder/'receipt.json').exists():raise SystemExit('Existing service attempt retained')
rec=dict(source_run=run,task=plan['task'],block=plan['block'],model_calls=0,old_score_not_replaced=True,
 original_outcome=plan['source_outcome'],kind='independent_frozen_jar_verifier_recheck',state='preflight',
 restored_from_attempt=str(origin),image_id=old['image_id'],task_digest=old['task_digest'],task_root=str(task),
 verification_workdir='/root',start=time.time())
def call(*args,input=None,timeout=120):
 p=subprocess.run(['docker',*args],input=input,capture_output=True,timeout=timeout)
 if p.returncode:raise RuntimeError(p.stderr.decode(errors='replace')[-1200:])
 return p.stdout
def put(path,b):
 call('exec','-i',name,'python3','-c','import pathlib,sys;p=pathlib.Path(sys.argv[1]);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(sys.stdin.buffer.read())',path,input=b)
def execute(args,label,budget):
 with (folder/(label+'.stdout')).open('wb') as out,(folder/(label+'.stderr')).open('wb') as err:
  p=subprocess.Popen(['docker','exec','-w','/root',name,*args],stdout=out,stderr=err);start=time.monotonic();stop=None
  while p.poll() is None:
   if shutil.disk_usage(D).free<10*1024**3 or time.monotonic()-start>budget:
    stop='D reserve or fixed timeout';subprocess.run(['docker','stop','-t','2',name],capture_output=True,timeout=20);p.wait(timeout=20);break
   time.sleep(2)
 result=dict(returncode=p.returncode,elapsed=time.monotonic()-start)
 if stop:result['stopped']=stop
 return result
started=False
try:
 assert old['build']['returncode']==0 and old['built_jars'],'Original frozen patch build must succeed first'
 assert task_digest(task)==old['task_digest'],'Original verifier/task files changed'
 assert shutil.disk_usage(D).free>=15*1024**3,'D start15GiB'
 mem=int(next(l.split()[1] for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable:')))*1024
 assert mem>=4.5*1024**3,'Need4.5GiB available RAM for serial4GiB service'
 # No package download into the task. Provision small, pinned pure Python verifier deps on D.
 deps=D/'.cache/remaining4-verifier-requests';temp=O/'verifier-install-tmp';temp.mkdir(exist_ok=True)
 if not (deps/'requests').is_dir():
  import os
  env=dict(os.environ,TMPDIR=str(temp),UV_CACHE_DIR=str(D/'.cache/remaining4-uv'))
  setup=subprocess.run(['/home/eraser/.local/bin/uv','pip','install','--python',sys.executable,'--target',str(deps),'requests==2.31.0'],env=env,capture_output=True,timeout=180)
  (folder/'dependency_setup.stdout').write_bytes(setup.stdout);(folder/'dependency_setup.stderr').write_bytes(setup.stderr)
  assert setup.returncode==0,'Verifier dependency setup failed'
 call('start',name);started=True
 rec['service_pid_limit']=1024
 call('update','--pids-limit','1024',name)
 call('cp',str(D/'.cache/dialogue-offline-pytest'),name+':/tmp/replay-pytest')
 call('cp',str(deps),name+':/tmp/replay-requests')
 # Hardlink captured artifacts: no rerun of method code, no duplicate large evidence archive.
 archive=origin/'before_verifier.tar.gz';shutil.copyfile(origin/'before_verifier.json',folder/'before_verifier.json')
 if not (folder/'before_verifier.tar.gz').exists():__import__('os').link(archive,folder/'before_verifier.tar.gz')
 rec['source_archive_sha256']=sha(archive.read_bytes())
 deployed=[]
 for module in ['core','processing','server','indexing-service']:
  path=f'/root/druid/{module}/target/druid-{module}-0.20.0.jar';expected=old['changed_files'][path]['sha256']
  actual=call('exec',name,'sha256sum',path).decode().split()[0];assert actual==expected
  destination=f'/opt/druid/lib/druid-{module}-0.20.0.jar'
  call('exec',name,'cp',path,destination);assert call('exec',name,'sha256sum',destination).decode().split()[0]==expected
  deployed.append(dict(module=module,source=path,destination=destination,sha256=expected))
 rec['deployed_jars']=deployed
 # Preserve all six original services, ports, extension/security settings and verifier assertions.
 # Only heap/direct buffers/worker-processing capacity are bounded for this tiny sampler workload.
 cfgscript=r'''import pathlib,re,json,difflib
root=pathlib.Path('/opt/druid');changes=[]
for role,heap in [('coordinator-overlord',768),('broker',384),('router',256),('historical',384),('middleManager',128)]:
 p=root/'conf/druid/single-server/small'/role/'jvm.config';before=p.read_text();after=re.sub(r'-Xms\S+', '-Xms128m',before);after=re.sub(r'-Xmx\S+', '-Xmx'+str(heap)+'m',after);after=re.sub(r'-XX:MaxDirectMemorySize=\S+','-XX:MaxDirectMemorySize=256m',after)
 if 'MaxDirectMemorySize' not in after:after+='\n-XX:MaxDirectMemorySize=256m\n'
 if 'ActiveProcessorCount' not in after:after+='\n-XX:ActiveProcessorCount=2\n-XX:ParallelGCThreads=2\n-XX:ConcGCThreads=1\n-Xss512k\n'
 p.write_text(after);changes.append(dict(path=str(p),before=before,after=after))
 p=p.parent/'runtime.properties';before=p.read_text();after=before
 for key,val in [('druid.processing.buffer.sizeBytes','32MiB'),('druid.processing.numThreads','1'),('druid.cache.sizeInBytes','32MiB')]:
  after=re.sub(r'(?m)^'+re.escape(key)+r'=.*$',key+'='+val,after)
 p.write_text(after)
 if before!=after:changes.append(dict(path=str(p),before=before,after=after))
p=root/'conf/zk/jvm.config';before=p.read_text();after=re.sub(r'-Xms\S+','-Xms64m',before);after=re.sub(r'-Xmx\S+','-Xmx128m',after)
if 'ActiveProcessorCount' not in after:after+='\n-XX:ActiveProcessorCount=2\n-XX:ParallelGCThreads=2\n-XX:ConcGCThreads=1\n-Xss512k\n'
p.write_text(after);changes.append(dict(path=str(p),before=before,after=after))
print(json.dumps(changes))
'''
 adaptations=json.loads(call('exec',name,'python3','-c',cfgscript));rec['resource_adaptation']='All original six services; serial4GiB/no swap. Explicit heap and processing/cache buffer reduction only; no patch/security/assertion changes.'
 (folder/'resource_configuration_changes.json').write_text(json.dumps(adaptations,indent=2)+'\n')
 (folder/'resource_configuration.diff').write_text(''.join(''.join(difflib.unified_diff(c['before'].splitlines(True),c['after'].splitlines(True),fromfile=c['path']+'.original',tofile=c['path'])) for c in adaptations))
 # Isolate service/verification from external networks; preserve internal Docker interface for JVM host binding.
 networks=json.loads(call('inspect','--format','{{json .NetworkSettings.Networks}}',name))
 for net in networks:call('network','disconnect',net,name)
 rec['verification_network']='none, Docker networks disconnected before original verifier'
 # Docker removes the container hostname's address when its final network is detached.
 # Resolve only this sandbox's own hostname to loopback, without external connectivity.
 hostfix="import socket,pathlib,json;h=socket.gethostname();p=pathlib.Path('/etc/hosts');b=p.read_text();line='127.0.0.1 '+h+'\\n';a=b if any(h in l.split()[1:] for l in b.splitlines() if not l.startswith('#')) else b+line;p.write_text(a);print(json.dumps(dict(hostname=h,before=b,after=a)))"
 hostrec=json.loads(call('exec',name,'python3','-c',hostfix))
 (folder/'local_hostname_mapping.json').write_text(json.dumps(hostrec,indent=2)+'\n')
 call('exec','-d','-w','/opt/druid',name,'/bin/bash','-lc','exec ./bin/start-single-server-small > /root/druid-service.log 2>&1')
 ready=False
 for _ in range(150):
  if shutil.disk_usage(D).free<10*1024**3:raise RuntimeError('D stop reserve')
  probe=subprocess.run(['docker','exec',name,'curl','--max-time','2','--fail','-s','http://localhost:8888/status'],capture_output=True,timeout=8)
  if probe.returncode==0:
   (folder/'router_status.json').write_bytes(probe.stdout);ready=True;break
  time.sleep(2)
 rec['router_ready']=ready
 assert ready,'Original router not healthy; do not count connection failures as task failures'
 # Only now expose the original test implementation to a verifier-only environment.
 call('cp',str(task/'verifier'),name+':/verifier')
 pyenv=['env','PYTHONPATH=/tmp/replay-pytest:/tmp/replay-requests','PYTEST_DISABLE_PLUGIN_AUTOLOAD=1']
 canary=r'''import sys,json,requests,time
sys.path.insert(0,'/verifier');import test_outputs as t
records=[]
old=requests.post
def record(*args,**kwargs):
 r=old(*args,**kwargs);records.append(dict(url=args[0],status=r.status_code,response=r.text));return r
requests.post=record
deadline=time.monotonic()+180
while True:
 try:t.test_legitimate_requests_still_work()
 except requests.exceptions.RequestException as exc:
  records.append(dict(status=None,error_type=type(exc).__name__,error=str(exc)))
  open('/root/sampler_canary.json','w').write(json.dumps(records,indent=2))
  if time.monotonic()>deadline:raise
  time.sleep(2);continue
 open('/root/sampler_canary.json','w').write(json.dumps(records,indent=2))
 last=records[-1]
 if last['status']==200 and json.loads(last['response']).get('numRowsRead',0)>0:break
 if time.monotonic()>deadline:raise AssertionError('Real sampler unavailable; preserve actual HTTP evidence rather than accepting router-only readiness')
 time.sleep(2)
'''
 put('/root/sampler_canary.py',canary.encode());rec['sampler_canary']=execute(pyenv+['python3','/root/sampler_canary.py'],'sampler_canary',240)
 (folder/'sampler_canary.json').write_bytes(call('exec',name,'cat','/root/sampler_canary.json'))
 assert rec['sampler_canary']['returncode']==0,'Real sampler readiness failed; original weak checks must not mask infrastructure'
 rec['verification']=execute(pyenv+['python3','-m','pytest','/verifier/test_outputs.py','--junitxml=/root/druid-recheck.xml','-p','no:cacheprovider','-rA','-v'],'verifier',300)
 if rec['verification']['returncode'] in [0,1] and not rec['verification'].get('stopped'):
  raw=call('exec',name,'cat','/root/druid-recheck.xml');(folder/'replay-junit.xml').write_bytes(raw);tests=list(ET.fromstring(raw).iter('testcase'))
  rec['verification'].update(tests=len(tests),passed=sum(not any(n.tag in ['failure','error','skipped'] for n in t) for t in tests),errors=sum(t.find('error') is not None for t in tests),skipped=sum(t.find('skipped') is not None for t in tests))
 rec['state']='independent_verifier_only_completed'
except Exception as exc:rec.update(state='blocked_or_partial',error=type(exc).__name__+': '+str(exc))
finally:
 if started:
  for path in ['/root/druid-service.log']:
   p=subprocess.run(['docker','exec',name,'cat',path],capture_output=True,timeout=20)
   if p.returncode==0:(folder/Path(path).name).write_bytes(p.stdout)
  # Preserve service diagnostics regardless of score/readiness outcome.
  archive_logs="import pathlib,tarfile,sys;root=pathlib.Path('/opt/druid/var/sv');a=tarfile.open(fileobj=sys.stdout.buffer,mode='w|gz');[(a.add(str(p),arcname='service_logs/'+p.name,recursive=False)) for p in sorted(root.glob('*.log')) if p.is_file() and not p.is_symlink() and p.stat().st_size<12*1024**2];a.close()"
  raw=subprocess.run(['docker','exec',name,'python3','-c',archive_logs],capture_output=True,timeout=60)
  if raw.returncode==0 and len(raw.stdout)<40*1024**2:(folder/'service_logs.tar.gz').write_bytes(raw.stdout)
  subprocess.run(['docker','stop','-t','3',name],capture_output=True,timeout=25)
 (folder/'executed_queue_source.py').write_bytes(Path(__file__).read_bytes())
 rec['end']=time.time();(folder/'receipt.json').write_text(json.dumps(rec,indent=2)+'\n');print(run,rec['state'],rec.get('error'),rec.get('verification'),flush=True)
