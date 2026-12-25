"""Run only the capture command in our stopped infrastructure-failed container."""
import json,shlex,subprocess
from pathlib import Path
from notification_artifact_capture import SNAPSHOT
import publish_meeting_results as clean
D=Path('/mnt/d/project/skillrevise-handoff-experiments');name='fix-build-google-auto-notification-e71586282faf-main-1'
data=json.loads(subprocess.check_output(['docker','inspect',name]))[0]
assert data['State']['Status']=='exited' and data['Config']['Image']=='meeting-infra-google-001:20261130-v1'
cfg=dict(base='/tmp/notice-retained-diagnostic',phase='baseline',roots=['/app','/root','/output','/outputs','/workspace','/home/travis/build/failed'])
python='/opt/benchflow/openhands-runtime/python/cpython-3.12.14-linux-x86_64-gnu/bin/python3'
shell='if command -v python3 >/dev/null 2>&1; then CAPTURE_PY=python3; else CAPTURE_PY='+python+'; fi\n"$CAPTURE_PY" - '+shlex.quote(json.dumps(cfg))+" <<'NOTIFICATION_CAPTURE_PY'\n"+SNAPSHOT+'\nNOTIFICATION_CAPTURE_PY'
subprocess.run(['docker','start',name],check=True,capture_output=True)
try:
 p=subprocess.run(['docker','exec','-u','0',name,'sh','-c',shell],capture_output=True,timeout=120)
 row=dict(returncode=p.returncode,stdout=clean.clean(p.stdout).decode(errors='replace'),stderr=clean.clean(p.stderr).decode(errors='replace'),model_calls=0)
 (D/'runs/notice-retained-google-capture-diagnostic-20261215.json').write_text(json.dumps(row,indent=2)+'\n');print(json.dumps(row))
finally:subprocess.run(['docker','stop','-t','2',name],check=True,capture_output=True)
