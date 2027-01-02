from pathlib import Path
import json,subprocess,hashlib
base=Path(__file__).resolve().parent
d=base.parent/'runs/flink-query/stages/run_01_attempt_03'
r=json.loads((d/'VERIFIER_RECOVERY.json').read_text())
tar=d/'actual-output.tar.gz'
assert hashlib.sha256(tar.read_bytes()).hexdigest()==r['output_sha256']
code=base/'SourceCheck.java'
cid=subprocess.check_output(['docker','run','--network','none','--hostname','localhost','--platform','linux/amd64','--pull=never','--cpus','1','--memory','1g','--detach',r['original_image'],'sleep','240'],text=True).strip()
def call(*args):return subprocess.check_output(['docker',*map(str,args)],text=True,timeout=120)
try:
    call('cp',tar,cid+':/tmp/agent.tar.gz')
    call('cp',code,cid+':/tmp/SourceCheck.java')
    call('exec',cid,'tar','-xzf','/tmp/agent.tar.gz','-C','/app/workspace')
    jar='target/LongestSessionPerJob-jar-with-dependencies.jar'
    assert call('exec',cid,'sha256sum',jar).split()[0]==r['members'][jar]
    out=call('exec',cid,'java','-cp',jar+':/opt/flink/lib/*','/tmp/SourceCheck.java')
    print(out)
    assert out.count('running=true -> false records=')==2
    (base/'SOURCE_CHECK.json').write_text(json.dumps(dict(output=out,archive_sha256=r['output_sha256'],jar_sha256=r['members'][jar],checker_sha256=hashlib.sha256(code.read_bytes()).hexdigest(),diagnostic_only=True,context='Original classes, original data, counting SourceContext before and after Flink InstantiationUtil.clone, no grade changes'),indent=2))
finally:call('stop','-t','1',cid)
