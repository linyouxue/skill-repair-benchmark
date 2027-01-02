"""Flink verifier-only recovery on the original local image. No model or credential access."""
import sys,json,hashlib,tarfile,subprocess,datetime,time
from pathlib import Path,PurePosixPath
if not __debug__:raise RuntimeError('checks required')
b=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def docker(*args,timeout=60):
    return subprocess.check_output(['docker',*map(str,args)],timeout=timeout,text=True).strip()
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
s=read(b/'plan.json')['tasks']['flink-query']['slots'][int(sys.argv[1])-1]
d=Path(s['output_path'])
t=Path(s['task_path'])
m=read(d/'method_result.json')
assert not m['execution_ok'] and m['reward'] is None and m['verifier_error']=='verifier crashed: Command timed out after 10 seconds'
assert read(d/'ENVIRONMENT_ACCEPTANCE.json')['failure_classes']==['native_execution_incomplete']
assert read(d/'NATIVE_RESPONSES_TRANSPORT_GATE.json')['passed']
tar=d/'actual-output.tar.gz'
assert sha(tar)==read(d/'OUTPUT_EXPORT.json')['sha256']
for k,h in s['prepared_sha256'].items():assert sha(t/k)==h,k
with tarfile.open(tar) as arc:
    members={}
    for f in arc:
        path=PurePosixPath(f.name)
        assert not path.is_absolute() and '..' not in path.parts and (f.isdir() or f.isfile())
        if f.isfile():
            assert path.parts[0] in ('src','target','pom.xml','out.txt') and str(path) not in members
            members[str(path)]=hashlib.sha256(arc.extractfile(f).read()).hexdigest()
assert members['pom.xml']==s['core_sha256']['environment/workspace/pom.xml']
old=m['rollout_id']+'-main-1'
details=json.loads(docker('inspect','--format','{{json .State}}',old))
assert not details['Running'] and not details['OOMKilled']
image=docker('inspect','--format','{{.Image}}',old)
assert docker('image','inspect','--format','{{.Architecture}}',image)=='amd64'
assert docker('inspect','--format','{{.HostConfig.NanoCpus}} {{.HostConfig.Memory}}',old)=='4000000000 4294967296'
assert 'timeout_sec: 600.0' in (t/'task.md').read_text()
assert not (d/'VERIFIER_RECOVERY.json').exists()
case=d/'verifier-recovery'/('check-'+str(time.time_ns()))
case.mkdir(parents=True)
name='flink-verify-'+str(time.time_ns())
report=dict(start=now(),model_calls=0,original_method_result_sha256=sha(d/'method_result.json'),rollout_id=m['rollout_id'],original_image=image,
    output_sha256=sha(tar),original_score=m['reward'],prior_error=m['verifier_error'],members=members,verifier_script_sha256=sha(t/'verifier/native_grade.py'),
    recovery_script_sha256=sha(Path(__file__)),cpus=4,memory_bytes=4294967296,network='none',hostname='localhost',outer_timeout=600,passed=False,
    directory=str(case.relative_to(d)),log_scope='Fresh isolated grading process. Agent workspace from pre-grading tar and unchanged image data. Original job files unchanged.')
cid=docker('run','--pull=never','--platform','linux/amd64','-d','--network','none','--hostname','localhost','--cpus','4','--memory','4096m','--name',name,image,'sleep','1200')
try:
    assert '127.0.0.1' in docker('exec',cid,'getent','hosts','localhost') or '::1' in docker('exec',cid,'getent','hosts','localhost')
    docker('cp',tar,cid+':/tmp/agent.tar.gz')
    docker('cp',t/'verifier',cid+':/verifier')
    proof={'/tmp/agent.tar.gz':sha(tar)}
    proof.update({'/app/workspace/'+k.removeprefix('environment/workspace/'):v for k,v in s['core_sha256'].items() if k.startswith('environment/workspace/')})
    proof.update({'/'+k:v for k,v in s['prepared_sha256'].items() if k.startswith('verifier/')})
    def verify(expected):
        for line in docker('exec',cid,'sha256sum',*expected).splitlines():
            h,f=line.split(None,1)
            assert expected.pop(f)==h
        assert not expected
    verify(proof)
    docker('exec',cid,'tar','-xzf','/tmp/agent.tar.gz','-C','/app/workspace')
    verify({'/app/workspace/'+k:v for k,v in members.items()})
    report['input_verifier_and_candidate_file_hashes_checked']=True
    report['grading_start']=now()
    with (case/'native-test-output.txt').open('xb') as log:
        proc=subprocess.run(['docker','exec',cid,'timeout','600','bash','/verifier/test.sh'],stdout=log,stderr=subprocess.STDOUT,timeout=630)
    report.update(grading_stop=now(),return_code=proc.returncode)
    docker('cp',cid+':/logs/verifier',case/'verifier')
    assert proc.returncode==0
    v=case/'verifier'
    acc=read(v/'accuracy.json')
    assert float((v/'reward.txt').read_text())==acc['reward']==acc['score']
    report.update(reward=acc['score'],correct_items=acc.get('correct_items'),total_items=acc.get('total_items'),task_passed=acc['task_passed'],failure=acc.get('failure_class'),
         files={f.name:sha(f) for f in v.iterdir() if f.is_file()})
    report['oom_killed']=docker('inspect','--format','{{.State.OOMKilled}}',cid)
    assert report['oom_killed']=='false'
    assert 'UnknownHostException' not in (v/'flink.stderr').read_text(errors='replace')
    report['passed']=True
finally:
    docker('stop','-t','1',cid)
    report['end']=now()
    (case/'receipt.json').write_text(json.dumps(report,indent=2))
if report['passed']:
    with (d/'VERIFIER_RECOVERY.json').open('x') as out:json.dump(report,out,indent=2)
    print(report['reward'],report['correct_items'],report['total_items'],report['failure'])
