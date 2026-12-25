"""Zero-model native Java-image capture canary using the retained runtime."""
import json,subprocess
from pathlib import Path
from notification_artifact_capture import SNAPSHOT
D=Path('/mnt/d/project/skillrevise-handoff-experiments')
rows=json.loads((D/'results/Intermediate-Evidence-Supplement/delivery_index.json').read_text())['runs']
route=json.loads(Path('/home/eraser/skillrevise-handoff-experiments/runs/notification-completion-20261214/replay_routes.json').read_text())
rid=next(r['run'] for r in rows if r['run'].endswith('c3a4b25b6001'))
image=next(r['route']['image_id'] for r in route if r.get('run_id')==rid)
code='''import sys,json,hashlib
from pathlib import Path
code=CODE
cfg=dict(base='/tmp/capture',roots=['/tmp/canary-output'],phase='baseline')
Path('/tmp/canary-output').mkdir()
sys.argv=['capture',json.dumps(cfg)];exec(code)
Path('/tmp/canary-output/value.json').write_text('{"probe":true}')
cfg['phase']='before_verifier';sys.argv=['capture',json.dumps(cfg)];exec(code)
saved=json.loads(Path('/tmp/capture/before_verifier.json').read_text())
assert saved['changed']['/tmp/canary-output/value.json']['sha256']==hashlib.sha256(b'{"probe":true}').hexdigest()
print(json.dumps(dict(passed=True,model_calls=0,task_scoring_calls=0,python=sys.executable,changed_files=len(saved['changed']))))
'''.replace('CODE',repr(SNAPSHOT),1)
shell='if command -v python3 >/dev/null 2>&1; then CAPTURE_PY=python3; else CAPTURE_PY=/opt/benchflow/openhands-runtime/python/cpython-3.12.14-linux-x86_64-gnu/bin/python3; fi; "$CAPTURE_PY" -'
p=subprocess.run(['docker','run','--rm','-i','--network','none','--read-only','--tmpfs','/tmp:rw,nosuid,nodev,size=16m','-v','benchflow-openhands-runtime-v2-glibc231:/opt/benchflow/openhands-runtime:ro','--entrypoint','/bin/sh',image,'-c',shell],input=code.encode(),capture_output=True,timeout=60)
out=D/'runs/notice-java-capture-canary-20261215.json'
out.write_text(json.dumps(dict(returncode=p.returncode,stdout=p.stdout.decode(),stderr=p.stderr.decode(),image_id=image),indent=2)+'\n')
assert p.returncode==0,p.stderr.decode()
print(p.stdout.decode())
