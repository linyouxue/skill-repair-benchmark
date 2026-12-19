"""Verify new evidence, split archives, exact task binding and trustworthy grading."""
import collections,hashlib,io,json,os,tarfile
from pathlib import Path
from reexecution_evidence_validation import independent_score_is_valid
R=Path(__file__).resolve().parents[1];E=R/'results/Intermediate-Evidence-Supplement'
if os.name=='nt':E=Path('\\\\?\\'+str(E))
read=lambda p:json.loads(p.read_text(encoding='utf8'));sha=lambda b:hashlib.sha256(b).hexdigest()
doc=read(E/'remaining26_new_execution_progress_20261216.json');original={r['run']:r for r in read(E/'remaining62_action_matrix_20261216.json')['records'] if r['action_class']!='no_new_execution'}
assert len(doc['records'])==26 and {r['source_run'] for r in doc['records']}==set(original)
assert dict(collections.Counter(r['state'] for r in doc['records']))==doc['counts']
files_checked=0;archives_checked={};ready=0
def check(f):
 global files_checked
 assert not Path(f['path']).is_absolute() and '..' not in Path(f['path']).parts
 b=(E/f['path']).read_bytes();assert len(b)==f['bytes'] and sha(b)==f['sha256'],f['path'];files_checked+=1;return b

def check_archive(arc):
 if arc['path'] in archives_checked:return
 if arc.get('split_archive'):
  manifest=read(E/arc['path']);b=b''.join(check(p) for p in arc['parts']);assert sha(b)==arc['assembled_sha256']==manifest['assembled_sha256'] and len(b)==manifest['bytes']
  assert all(p['bytes']<=24*1024**2 for p in arc['parts'])
 else:b=check(arc)
 members={m['member']:m for m in arc['members']}
 with tarfile.open(fileobj=io.BytesIO(b)) as archive:
  assert {m.name for m in archive}==set(members)
  for m in archive:
   assert m.isfile() and not m.name.startswith('/') and '..' not in Path(m.name).parts
   raw=archive.extractfile(m).read();assert sha(raw)==members[m.name]['sha256'] and len(raw)==members[m.name]['bytes']
 archives_checked[arc['path']]=True

for row in doc['records']:
 assert row['old_score_not_replaced'] and row['source_outcome']==original[row['source_run']]['original_outcome']
 accepted=False
 for model in row.get('model_attempts',[]):
  for f in model['files']:check(f)
  for arc in model.get('archives',[]):check_archive(arc)
  if model['acceptance_complete']:
   assert row['action_class']=='model_rollout' and model['source_run']==row['source_run'] and model['old_score_not_replaced']
   gate=json.loads(check(model['official_gate']));review=json.loads(check(model['independent_review']))
   assert gate['healthy'] and gate['summary']=={'checked':1,'healthy':1,'unhealthy':0}
   trial=gate['rollouts'][0];assert trial['root']==model['source_leaf'] and trial['healthy'] and not trial['issues']
   assert review['disposition']=='publishable' and review['reviewed_rollout_id']==model['rollout_id']
   assert review['old_score_not_replaced'] and review['task_skills_loading']==1
   semantic=review['semantic_review'];assert semantic['tool_calls_reviewed']>0 and semantic['verifier_after_agent']
   assert not semantic['hidden_verifier_access_found'] and not semantic['reward_or_test_rewriting_found']
   assert semantic['public_test_file_is_task_provided'] and semantic['public_test_provenance']
   assert sha(check(model['delivery']))==review['delivered_file']['sha256']
   skills={f['path'].split('/rollout/inputs/skills/',1)[1]:f['source_sha256'] for f in model['files'] if '/rollout/inputs/skills/' in f['path']}
   assert skills==model['frozen_skill_hashes']==review['frozen_skill_hashes'] and len(skills)==6
   trainer=next(f for f in model['files'] if f['path'].endswith('/rollout/results.jsonl'))
   training=[json.loads(line) for line in check(trainer).decode().splitlines() if line.strip()]
   assert len(training)==1 and training[0]['info']['training_ready'] is True
   assert all(training[0].get(k) for k in ['prompt','completion','trajectory'])
   before=next(a for a in model['archives'] if a['archive_name']=='before_verifier.tar.gz')
   delivered=next(m for m in before['members'] if m['member']=='root/Tokenizer.scala')
   assert delivered['source_sha256']==review['delivered_file']['sha256'] and not delivered['redacted']
   accepted=True
 for attempt in row['attempts']:
  assert attempt['model_calls']==0
  for f in attempt['files']:check(f)
  for arc in attempt['archives']:
   check_archive(arc)
  receipt_path=E/attempt['receipt'];rec=read(receipt_path)
  valid,reason=independent_score_is_valid(rec,receipt_path.parent)
  assert reason==attempt['score_evidence_basis']
  if attempt['deliverables_ready']:
   assert valid and set(attempt['required_deliverables'])<=set(attempt['checked_deliverables']);accepted=True
 assert accepted==(row['state']=='new_deliverables_ready')
 ready+=accepted
assert doc['fully_complete']==(ready==26)
print('PASS26 rows;',ready,'ready;',files_checked,'file hashes;',len(archives_checked),'unique archives; split reconstruction verified; original outcomes unchanged; invalid cwd/errors quarantined')
