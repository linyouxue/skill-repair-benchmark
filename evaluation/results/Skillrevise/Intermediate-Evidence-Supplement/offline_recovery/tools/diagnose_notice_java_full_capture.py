"""No-model capture canary against actual Java runtime image and full roots."""
import json,shlex,subprocess,time
from pathlib import Path
from notification_artifact_capture import SNAPSHOT
D=Path('/mnt/d/project/skillrevise-handoff-experiments')
name='fix-build-google-auto-notification-e71586282faf-main-1'
image=subprocess.check_output(['docker','inspect','--format','{{.Image}}',name],text=True).strip()
cfg=dict(base='/tmp/notice-full-canary',phase='baseline',roots=['/app','/root','/output','/outputs','/workspace','/home/travis/build/failed'])
python='/opt/benchflow/openhands-runtime/python/cpython-3.12.14-linux-x86_64-gnu/bin/python3'
shell='if command -v python3 >/dev/null 2>&1; then CAPTURE_PY=python3; else CAPTURE_PY='+python+'; fi\n"$CAPTURE_PY" - '+shlex.quote(json.dumps(cfg))+" <<'NOTIFICATION_CAPTURE_PY'\n"+SNAPSHOT+'\nNOTIFICATION_CAPTURE_PY'
start=time.time()
p=subprocess.run(['docker','run','--rm','--name','notice-java-full-capture-canary','--network','none','--read-only','--memory','512m','--cpus','1','--tmpfs','/tmp:rw,nosuid,nodev,size=64m','-v','benchflow-openhands-runtime-v2-glibc231:/opt/benchflow/openhands-runtime:ro','-v','benchflow-verifier-tools-v1:/root/.local/bin:ro','--entrypoint','/bin/sh',image,'-c',shell],capture_output=True,timeout=120)
row=dict(image_id=image,returncode=p.returncode,stdout=p.stdout.decode(errors='replace'),stderr=p.stderr.decode(errors='replace'),wall_time=time.time()-start,model_calls=0)
(D/'runs/notice-java-full-capture-canary-20261215.json').write_text(json.dumps(row,indent=2)+'\n')
print(json.dumps(row))
