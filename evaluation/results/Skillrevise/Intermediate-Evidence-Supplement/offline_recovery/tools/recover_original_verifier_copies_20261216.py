"""Recover original deliveries already copied by frozen verifiers; no scoring."""
import collections,hashlib,json,re
from pathlib import Path
from benchflow._utils.task_authoring import task_digest
import publish_meeting_results as clean
D=Path('/mnt/d/project/skillrevise-handoff-experiments');E=D/'results/Intermediate-Evidence-Supplement';ROOT=Path('/home/eraser/skillrevise-handoff-experiments')
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
for env in [D/'.env.unified.local',ROOT/'.env.unified.local']:
 if env.exists():
  for line in env.read_text().splitlines():
   if '=' not in line or line.lstrip().startswith('#'):continue
   k,v=line.split('=',1);v=v.strip().strip('"\'')
   if re.search('KEY|TOKEN|SECRET|PASSWORD',k) and len(v)>12 and not v.startswith(('$','<')):clean.secrets.add(v)
def put(path,raw):
 b=clean.clean(raw);assert not re.search(rb'-----BEGIN (?:OPENSSH |RSA )?PRIVATE KEY',b)
 path.parent.mkdir(exist_ok=True,parents=True);path.write_bytes(b)
 return dict(path=path.relative_to(E).as_posix(),source_sha256=sha(raw),published_sha256=sha(b),bytes=len(b))
def save(p,x):put(p,(json.dumps(x,ensure_ascii=False,indent=2)+'\n').encode())
doc=read(E/'delivery_index.json');sources=read(D/'.cache/delivery-review/sources.private.json');reg=read(E/'notice110_recovery_registry.json');by={r['run']:r for r in reg['runs']};closed=[];partials=[]
specs=[('28ab0ee7f809','/root/latex_formula_extraction.md','verifier/latex_formula_extraction.md'),('22fbd85eab79','/root/output/object.obj','verifier/outputs/object.obj'),('7a7c89a1f8cc','/root/output/object.obj','verifier/outputs/object.obj'),('e967f571fb5e','/root/test_demand.xlsx','verifier/test_demand_modified.xlsx'),('92f072dc878a','/root/test_demand.xlsx','verifier/test_demand_modified.xlsx'),('a689105f9008','/root/test-supply.xlsx','verifier/test-supply_modified.xlsx'),('8756fdb89379','/root/test-supply.xlsx','verifier/test-supply_modified.xlsx')]
def task_for(r):
 root=Path(sources[r['source_key']]);expected=read(E/r['run_configuration'])['task_digest']
 choices=[p/'tasks'/r['task'] for p in root.parents if (p/'tasks'/r['task']).is_dir()]+[ROOT/'runs/opus47-extension13-20261128/tasks'/r['task']]+[Path('/home/eraser')/p/'tasks'/r['task'] for p in ['skillsbench-unified-overlay-gpt52fail39','skillsbench-unified-overlay-gpt52fail39-legacy','skillsbench-unified-overlay','skillsbench-gold-core25-overlay']]
 for task in choices:
  if task.is_dir() and task_digest(task)==expected:return root,task,expected
 raise RuntimeError('Exact saved task source absent: '+r['run'])
def provenance(r,task,digest):
 folder=E/'saved_verifier_sources'/r['task']/digest.replace(':','-')[:16];files=[]
 for p in sorted((task/'verifier').iterdir()):
  if p.is_file() and p.suffix in ['.sh','.py','.mjs']:files.append(put(folder/p.name,p.read_bytes()))
 return dict(task_digest=digest,exact_task_digest_match=True,files=files,review='Read-only review of frozen copy and test logic; verifier source preserved for audit, never executed')
for suffix,path,saved_path in specs:
 r=next(r for r in doc['runs'] if r['run'].endswith(suffix));root,task,digest=task_for(r);f=next(f for f in r['files'] if f['path']==saved_path);raw=(root/saved_path).read_bytes();assert sha(raw)==f['sha256']
 script=(task/'verifier/test.sh').read_text();source=provenance(r,task,digest)
 if r['task']=='threejs-to-obj':assert 'cp -f /root/output/object.obj /logs/verifier/outputs/object.obj' in script
 elif r['task']=='latex-formula-extraction':assert 'cp /root/latex_formula_extraction.md /logs/verifier/latex_formula_extraction.md' in script
 elif r['task']=='shock-analysis-demand':assert 'cp "/root/test_demand.xlsx" /logs/verifier/test_demand_modified.xlsx' in script
 else:assert 'cp /root/test-supply.xlsx /logs/verifier/test-supply_modified.xlsx' in script
 folder=E/r['block']/r['condition']/r['run']/'recovered_original_deliveries';copy=put(folder/Path(path).name,raw)
 item=dict(run=r['run'],required_output=path,saved_path=saved_path,repository=f.get('repository'),file=copy,verifier_provenance=source,original_outcome=r['outcome'],status='original_required_delivery_file_recovered',scope='Original agent delivery copied by verifier, not a newly generated verifier answer. Recovers this required delivery file only; correctness is still the historical verifier result.')
 f.setdefault('previous_kind',f['kind']);f['kind']='original_delivery_verifier_copy';f['copy_provenance']=source
 if r['task']=='latex-formula-extraction':item['limit']='Rendered actual/expected images and comparison table are grader diagnostics, not additional agent delivery files.'
 if r['task']=='threejs-to-obj':item['limit']='Corrects prior verifier_generated_output classification: generator writes ground_truth/object.obj only; tests read agent output/object.obj. Original JS source remains linked separately through saved editor evidence.'
 save(folder/'recovery_manifest.json',item);closed.append(item)
 entry=by[r['run']];entry.setdefault('previous_recovery_status',entry['status']);entry.update(status=item['status'],closure='original_verifier_copy_closures_20261216.json',next_action='No rerun required to recover this original delivery file. Retain original score and run provenance.')
 save(E/r['block']/r['condition']/r['run']/'record.json',r)
# All five fuzz drivers, notes and original quick-run logs already exist in the same-run verifier exports.
r=next(r for r in doc['runs'] if r['run'].endswith('6aed5a5a7919'));root,task,digest=task_for(r);source=provenance(r,task,digest);folder=E/r['block']/r['condition']/r['run']/'recovered_original_deliveries';items=[]
for lib in ['arrow','black','ipython','minisgl','ujson']:
 for name in ['fuzz.py','notes_for_testing.txt','fuzz.log']:
  saved=f'verifier/{lib}/{name}';f=next(f for f in r['files'] if f['path']==saved);raw=(root/saved).read_bytes();assert sha(raw)==f['sha256'];items.append(dict(required_output=f'/app/{lib}/{name}',saved_path=saved,repository=f.get('repository'),file=put(folder/lib/name,raw)))
scan=next(s for s in read(D/'.cache/delivery-review/scan.private.json') if sha(s['source'].encode())==r['source_key']);call=next(t for t in scan['tools'] if t[0]==3);observation=next(o for n,t,o in scan['acp'] if t==call[1]);text='/app/arrow\n/app/black\n/app/ipython\n/app/minisgl\n/app/ujson\n';assert 'Result:\n'+text in observation
items.append(dict(required_output='/app/libraries.txt',file=put(folder/'libraries.txt',text.encode()),source='complete original printf/cat display',tool_line=3,call_id=call[1]))
item=dict(run=r['run'],files=items,verifier_provenance=source,original_outcome=r['outcome'],status='original_required_delivery_files_recovered',scope='15 same-run copied drivers/notes/logs plus original complete libraries.txt display. Existing virtualenv binaries are not repackaged; environment provenance remains in the saved execution configuration.',limit='The ujson driver was edited after the saved 10-second quick-run log. Preserve that sequence: the log is not falsely attributed to the final driver revision. No score or task-compliance result is changed.')
save(folder/'recovery_manifest.json',item);closed.append(item);entry=by[r['run']];entry.setdefault('previous_recovery_status',entry['status']);entry.update(status=item['status'],closure='original_verifier_copy_closures_20261216.json',next_action='No rerun for file recovery; retain the original quick-run/final-driver version mismatch as behavioral evidence.')
# ACC CSV is intentionally regenerated by the verifier, so do not certify it as pre-verifier original bytes.
r=next(r for r in doc['runs'] if r['run'].endswith('bc3c88775dfe'));root,task,digest=task_for(r);source=provenance(r,task,digest)
partials.append(dict(run=r['run'],verifier_provenance=source,original_agent_files_already_saved=['pid_controller.py','acc_system.py','simulation.py','tuning_results.yaml','acc_report.md'],unresolved_original_file='simulation_results.csv',reason='Frozen verifier deletes the preexisting CSV, regenerates simulation and then copies it. The copied CSV is a grading-phase result, not proof of original pre-verifier CSV bytes. Existing program copies and the post-verifier CSV require no rerun to archive.'))
save(E/'original_verifier_copy_closures_20261216.json',dict(closures=closed,partial_records=partials,model_calls=0,program_executions=0,scoring_calls=0))
save(E/'delivery_index.json',doc);reg['counts']=dict(collections.Counter(r['status'] for r in reg['runs']));reg['fully_complete']=False;save(E/'notice110_recovery_registry.json',reg)
put(E/'offline_recovery/tools/recover_original_verifier_copies_20261216.py',Path(__file__).read_bytes())
print(json.dumps(dict(closures=len(closed),partial_records=len(partials),counts=reg['counts'])))
