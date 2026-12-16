"""Unpack already-existing complete reproductions; no task or model execution."""
import collections,hashlib,json,os,re,tarfile
from pathlib import Path
R=Path(__file__).resolve().parents[1];E=R/'results/Intermediate-Evidence-Supplement'
if os.name=='nt':E=Path('\\\\?\\'+str(E))
read=lambda p:json.loads(p.read_text(encoding='utf8'));sha=lambda b:hashlib.sha256(b).hexdigest()
reg=read(E/'notice110_recovery_registry.json');rows={r['run']:r for r in read(E/'delivery_index.json')['runs'] if r['block']!='Archive'}
requirements={
 'manufacturing-equipment-maintenance':[f'app/output/q{i:02}.json' for i in range(1,6)],
 'pddl-airport-planning':['app/task01.txt','app/task02.txt'],
 'invoice-fraud-detection':['root/fraud_report.json'],
 'tictoc-unnecessary-abort-detection':['root/unnecessary_aborts.json'],
 'paper-anonymizer':[f'root/redacted/paper{i}.pdf' for i in range(1,4)]}
ready=[];not_ready=[]
for entry in reg['runs']:
 if entry['status'] not in ['historical_program_attempts_completed','patches_applied_to_pinned_image_project']:continue
 r=rows[entry['run']];patch=entry['status']=='patches_applied_to_pinned_image_project'
 wanted=requirements.get(r['task'])
 if not patch and not wanted:continue
 candidates=[(attempt,arc) for attempt in entry['attempts'] for arc in attempt['archives'] if arc['path'].endswith('/before_verifier.tar.gz')]
 chosen=None
 for attempt,arc in reversed(candidates):
  members={m['member']:m for m in arc['members']}
  if patch or set(wanted)<=set(members):chosen=(attempt,arc,members);break
 if not chosen:not_ready.append(dict(run=r['run'],reason='Not all required files in existing before-verifier archive'));continue
 attempt,arc,members=chosen;source=E/arc['path'];assert sha(source.read_bytes())==arc['published_sha256']
 if patch:
  wanted=[name for name in members if '/google/auto/' in '/'+name and not name.endswith(('.diff','.patch'))]
  if not wanted:not_ready.append(dict(run=r['run'],reason='No changed project sources in existing archive'));continue
 folder=E/'Ready-Without-New-Execution'/r['block']/r['run'];folder.mkdir(exist_ok=True,parents=True);outputs=[]
 with tarfile.open(source) as archive:
  for name in wanted:
   assert '..' not in Path(name).parts and not name.startswith('/')
   member=archive.getmember(name);assert member.isfile();b=archive.extractfile(member).read();assert sha(b)==members[name]['published_sha256'] and len(b)==members[name]['bytes']
   if name.endswith('.json'):json.loads(b)
   if name.endswith('.pdf'):assert b.startswith(b'%PDF')
   target=folder/'outputs'/name;target.parent.mkdir(exist_ok=True,parents=True);target.write_bytes(b)
   outputs.append(dict(path=target.relative_to(E).as_posix(),source_member=name,sha256=sha(b),bytes=len(b)))
 record=dict(run=r['run'],task=r['task'],block=r['block'],condition=r['condition'],decision='no_new_execution_needed',action='Unpacked already-saved reproduction artifacts, did not rerun programs/models/verifier',provenance_kind='existing_independent_patch_reconstruction' if patch else 'existing_independent_program_reproduction',files=outputs,source_archive=arc['path'],source_archive_sha256=arc['published_sha256'],source_phase=attempt['phase'],source_receipt=attempt['receipt'],original_score_not_replaced=True,old_original_file_gap_not_retroactively_closed=True,limit='These are already-existing independent recovery outputs, not old scored original bytes. They are separately labeled and never paired as original outputs with the old score.',task_contract=r['original_task_message'],model_calls=0,task_program_executions=0,scoring_calls=0)
 (folder/'manifest.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf8');ready.append(record)
out=dict(date='2026-12-16',ready=len(ready),outputs=sum(len(r['files']) for r in ready),ready_records=ready,not_ready=not_ready,model_calls=0,task_program_executions=0,scoring_calls=0)
(E/'ready_without_new_execution_20261216.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8');(E/'offline_recovery/tools/assemble_existing_ready_deliveries_20261216.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps(dict(ready=len(ready),files=out['outputs'],tasks=dict(collections.Counter(r['task'] for r in ready)),not_ready=not_ready)))
