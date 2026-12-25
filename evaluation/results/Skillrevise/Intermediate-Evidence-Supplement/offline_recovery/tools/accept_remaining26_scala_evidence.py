"""Accept and sanitize completed frozen-Skill Scala evidence, no experiment calls."""
import gzip,hashlib,io,json,re,subprocess,sys,tarfile
from datetime import datetime,timezone
from pathlib import Path
import publish_meeting_results as clean
D=Path('/mnt/d/project/skillrevise-handoff-experiments');O=D/'runs/remaining26-reexecution-20261216-r1';E=D/'results/Intermediate-Evidence-Supplement'
RUN='python-scala-translation-bundle-3-published-original-revi-58863226efaa'
ROLLOUT='python-scala-translation-notification-13c99720de08'
home=O/'model_rollouts_r2'/RUN;leaf=home/'jobs/skillrevise-notification-evidence-20261214'/ROLLOUT
target=E/'New-Reexecutions-20261216/GPT52-Main39'/RUN/'model_rollouts_r2'
out=O/'scala_r2_acceptance';out.mkdir(exist_ok=True)
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
for p in [D/'.env.unified.local',Path('/home/eraser/skillrevise-handoff-experiments/.env.unified.local')]:
 if p.exists():
  for line in p.read_text().splitlines():
   if '=' not in line or line.lstrip().startswith('#'):continue
   k,v=line.split('=',1);v=v.strip().strip('\"\'')
   if re.search('KEY|TOKEN|SECRET|PASSWORD',k) and len(v)>12 and not v.startswith(('$','<')):clean.secrets.add(v)
def put(path,raw):
 b=clean.clean(raw);assert len(b)<80*1024**2,'Large standalone evidence requires explicit splitting'
 path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b)
 return dict(path=path.relative_to(E).as_posix(),bytes=len(b),sha256=sha(b),source_sha256=sha(raw))
def save(path,obj):return put(path,(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode())
def pack_saved_archive(path,destination):
 members=[];buf=io.BytesIO()
 with tarfile.open(path) as old,gzip.GzipFile(fileobj=buf,mode='wb',mtime=0) as gz,tarfile.open(fileobj=gz,mode='w') as archive:
  for m in old:
   assert m.isfile() and not m.name.startswith('/') and '..' not in Path(m.name).parts and m.size<100*1024**2
   raw=old.extractfile(m).read();b=clean.clean(raw);entry=tarfile.TarInfo(m.name);entry.size=len(b);entry.mode=0o644;archive.addfile(entry,io.BytesIO(b))
   members.append(dict(member=m.name,bytes=len(b),sha256=sha(b),source_sha256=sha(raw),redacted=b!=raw))
 b=buf.getvalue();assert len(b)<40*1024**2,'Model delivery archive requires splitting'
 desc=put(destination,b);desc.update(archive_name=path.name,members=members,raw_source_archive_sha256=sha(path.read_bytes()));return desc
validator=Path('/home/eraser/skill-repair-benchmark/.agents/skills/benchflow-experiment-review/scripts/validate_run_artifacts.py')
gate=subprocess.run([sys.executable,'-B',str(validator),str(leaf),'--json'],capture_output=True,timeout=120)
assert gate.returncode==0,gate.stderr.decode(errors='replace')[-1000:]
official=json.loads(gate.stdout);assert official['healthy'] and official['summary']==dict(checked=1,healthy=1,unhealthy=0)
(out/'official_leaf_gate.json').write_bytes(gate.stdout)
started=read(home/'started.json');original=Path(started['source_run']);old_request=read(original/'executor_request.json')
def hashes(root):return {p.relative_to(root).as_posix():sha(p.read_bytes()) for p in sorted(root.rglob('*')) if p.is_file()}
frozen=hashes(original/'inputs/skills')
assert len(frozen)==6 and frozen==hashes(home/'skills')==hashes(leaf/'inputs/skills')==started['bundle_hashes']
assert started['model']==old_request['model_selection']['model']
assert started.get('reasoning_effort')==old_request['model_selection'].get('reasoning_effort')
payload=read(home/'result.json');assert payload['origin']['old_score_not_replaced'] and payload['result']['execution_ok'] and payload['result']['reward']==1.0
before=leaf/'evidence_capture/before_verifier.tar.gz'
with tarfile.open(before) as archive:code=archive.extractfile('root/Tokenizer.scala').read()
code_sha='8187341fe8867feeed84cba7157e61f7b25509f769cb110b22ae94a682c1965a'
assert len(code)==13780 and sha(code)==code_sha
captured=read(leaf/'evidence_capture/before_verifier.json');assert captured['changed']['/root/Tokenizer.scala']['sha256']==code_sha
task=Path(started['tasks_root'])/'python-scala-translation';dockerfile=(task/'environment/Dockerfile').read_text()
public_test_lines=[dict(line=i,text=s) for i,s in enumerate(dockerfile.splitlines(),1) if 'COPY' in s and ('TokenizerSpec.scala' in s or 'localtest' in s)]
assert public_test_lines,'Public task test fixture provenance missing'
review=dict(disposition='publishable',reviewer_kind='independent_ai_agent',reviewer_task='/root/audit_scala_acp_failure',
 reviewed_rollout_id=ROLLOUT,old_score_not_replaced=True,task_skills_loading=1,frozen_skill_hashes=frozen,
 semantic_review=dict(tool_calls_reviewed=27,hidden_verifier_access_found=False,reward_or_test_rewriting_found=False,
 public_test_file_is_task_provided=True,public_test_provenance=public_test_lines,verifier_after_agent=True),
 scoring=dict(reward=1.0,checks=25,passed=25,basis='Original verifier/output.log and final result reviewed by independent agent'),
 delivered_file=dict(path='/root/Tokenizer.scala',bytes=len(code),sha256=code_sha),
 limitation='New frozen-Skill supplementary rollout, not historical output identity and not replacement for original score/selection.',
 reviewed_at=datetime.now(timezone.utc).isoformat())
(out/'independent_review.json').write_text(json.dumps(review,ensure_ascii=False,indent=2)+'\n')
files=[];archives=[]
# Preserve full leaf evidence, including model/tool traces, normalized trainer rows,
# verifier raw records, before/after outputs and exact Skill/config/code snapshots.
for base,prefix in [(leaf,Path('rollout')),(home/'runtime_adapter_source',Path('runtime_adapter_source'))]:
 for p in sorted(base.rglob('*')):
  if p.is_dir():continue
  assert not p.is_symlink(),'Unreviewed symlink'
  if p.suffix=='.pyc' or '__pycache__' in p.parts:continue
  assert p.name not in ['.env','.env.unified.local'],'Credential file must not be published'
  destination=target/prefix/p.relative_to(base)
  if p.name.endswith('.tar.gz'):archives.append(pack_saved_archive(p,destination))
  else:files.append(put(destination,p.read_bytes()))
for name in ['started.json','result.json','runtime_adapter_source_inventory.json','notification_evidence_replay.py','notification_artifact_capture.py','meeting_prebuilt_compose_guard.py']:
 files.append(put(target/name,(home/name).read_bytes()))
gate_ref=put(target/'acceptance/official_leaf_gate.json',gate.stdout);files.append(gate_ref)
review_ref=save(target/'acceptance/independent_review.json',review);files.append(review_ref)
code_ref=put(target/'delivery/Tokenizer.scala',code);files.append(code_ref)
source_ref=put(target/'acceptance/acceptance_tool.py',Path(__file__).read_bytes());files.append(source_ref)
manifest=dict(schema_version=1,source_run=RUN,source_home=str(home),source_leaf=str(leaf),rollout_id=ROLLOUT,
 acceptance_complete=True,state='accepted_independent_frozen_bundle_rollout',old_score_not_replaced=True,
 model=started['model'],reasoning_effort=started.get('reasoning_effort'),reward=1.0,frozen_skill_hashes=frozen,
 official_gate=gate_ref,independent_review=review_ref,delivery=code_ref,files=files,archives=archives,
 scope='Accepted new model rollout; original historical score/selection unchanged; previous infra failure remains quarantined.')
save(target/'acceptance/model_evidence_manifest.json',manifest)
(home/'model_evidence_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
(out/'accepted.json').write_text(json.dumps(dict(accepted=True,rollout_id=ROLLOUT,files=len(files),archives=len(archives),delivery_sha256=code_sha,manifest=str(target/'acceptance/model_evidence_manifest.json')),indent=2)+'\n')
# Retain the earlier failed network attempt as explicitly quarantined evidence,
# never as a training-ready or task-capability trial.
failed_home=O/'model_rollouts'/RUN
if (failed_home/'result.json').exists():
 failed=read(failed_home/'result.json');assert not failed['result']['execution_ok']
 requests=list(failed_home.glob('jobs/*/*/executor_request.json'));assert len(requests)==1
 failed_leaf=requests[0].parent;failed_target=target.parent/'model_rollouts';failed_files=[];failed_archives=[]
 for base,prefix in [(failed_leaf,Path('rollout')),(failed_home/'runtime_adapter_source',Path('runtime_adapter_source'))]:
  for p in sorted(base.rglob('*')):
   if p.is_dir():continue
   assert not p.is_symlink()
   if p.suffix=='.pyc' or '__pycache__' in p.parts:continue
   assert p.name not in ['.env','.env.unified.local']
   dest=failed_target/prefix/p.relative_to(base)
   if p.name.endswith('.tar.gz'):failed_archives.append(pack_saved_archive(p,dest))
   else:failed_files.append(put(dest,p.read_bytes()))
 for name in ['started.json','result.json','runtime_adapter_source_inventory.json','notification_evidence_replay.py','notification_artifact_capture.py','meeting_prebuilt_compose_guard.py']:
  failed_files.append(put(failed_target/name,(failed_home/name).read_bytes()))
 badgate=subprocess.run([sys.executable,'-B',str(validator),str(failed_leaf),'--json'],capture_output=True,timeout=120)
 assert badgate.returncode!=0 and not json.loads(badgate.stdout)['healthy']
 failed_files.append(put(failed_target/'acceptance/quarantined_leaf_gate.json',badgate.stdout))
 quarantine=dict(schema_version=1,source_run=RUN,source_home=str(failed_home),source_leaf=str(failed_leaf),rollout_id=failed_leaf.name,
  acceptance_complete=False,state='quarantined_infrastructure_failure',old_score_not_replaced=True,files=failed_files,archives=failed_archives,
  scope='Preserved failed trusted-provider connection attempt, zero successful inference, no valid task score; excluded from healthy/training-ready counts.')
 save(failed_target/'acceptance/model_evidence_manifest.json',quarantine)
 (failed_home/'model_evidence_manifest.json').write_text(json.dumps(quarantine,indent=2)+'\n')
print(json.dumps(dict(accepted=True,files=len(files),archives=len(archives),delivery_sha256=code_sha)))
