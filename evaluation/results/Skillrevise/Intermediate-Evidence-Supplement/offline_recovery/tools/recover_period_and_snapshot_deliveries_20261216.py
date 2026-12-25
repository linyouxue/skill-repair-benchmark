"""Copy observed scalar outputs and same-run pre-verifier artifacts, no runs."""
import ast,collections,hashlib,json,re,tarfile
from pathlib import Path
from extract_saved_terminal_evidence import ANSI,display
from benchflow._utils.task_authoring import task_digest
D=Path('/mnt/d/project/skillrevise-handoff-experiments');E=D/'results/Intermediate-Evidence-Supplement';ROOT=Path('/home/eraser/skillrevise-handoff-experiments')
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
doc=read(E/'delivery_index.json');reg=read(E/'notice110_recovery_registry.json');by={r['run']:r for r in reg['runs']};sources=read(D/'.cache/delivery-review/sources.private.json');scans={sha(s['source'].encode()):s for s in read(D/'.cache/delivery-review/scan.private.json')};closures=[];unresolved=[]
def save(p,x):p.parent.mkdir(exist_ok=True,parents=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
for suffix in ['82d6de9db81a','56c720bb87a4']:
 r=next(r for r in doc['runs'] if r['run'].endswith(suffix));s=scans[r['source_key']];number=14 if suffix=='82d6de9db81a' else 13;call=next(t for t in s['tools'] if t[0]==number);acpline,observation=next((n,o) for n,tid,o in s['acp'] if tid==call[1])
 assert all(t[2]=='finish' for t in s['tools'] if t[0]>number)
 if suffix=='82d6de9db81a':
  assert call[3]['command']=='cat /root/period.txt';text=display(observation)
 else:
  assert call[3]['command']=="cat /root/period.txt && python - <<'PY'\nimport pathlib\np=pathlib.Path('/root/period.txt')\nprint('exists',p.exists())\ntext=p.read_text()\nprint('raw repr',repr(text))\nprint('float',float(text))\nPY"
  assert observation.rstrip().endswith('Exit code: 0');body=ANSI.sub('',observation);literal=re.search(r'(?m)^raw repr (.+)$',body);assert literal;text=ast.literal_eval(literal[1]);assert isinstance(text,str)
 assert text is not None and re.fullmatch(r'\d+\.\d{5}\n?',text)
 folder=E/r['block']/r['condition']/r['run']/'recovered_historical_outputs';folder.mkdir(exist_ok=True);b=text.encode();(folder/'period.txt').write_bytes(b);(folder/'source-observation.txt').write_text(observation)
 row=dict(run=r['run'],required_output='/root/period.txt',output=(folder/'period.txt').relative_to(E).as_posix(),sha256=sha(b),bytes=len(b),call_id=call[1],tool_line=number,acp_line=acpline,source_observation=(folder/'source-observation.txt').relative_to(E).as_posix(),task_contract=r['original_task_message'],original_outcome=r['outcome'],status='historical_delivery_text_recovered',scope='Exact observed scalar text/printed repr from original file read. No astronomical calculation or rescoring performed.')
 save(folder/'recovery_manifest.json',row);closures.append(row);entry=by[r['run']];entry.setdefault('previous_recovery_status',entry['status']);entry.update(status=row['status'],closure='scalar_snapshot_delivery_closures_20261216.json',next_action='No rerun required to recover this original period text.')
# Close only the already-recorded supplementary run itself, not its historical parent run.
r=next(r for r in doc['runs'] if r['run']=='pddl-airport-planning-notification-0420e2c8ea99');root=Path(sources[r['source_key']]);baseline=read(root/'evidence_capture/baseline_files.json');metadata=read(root/'evidence_capture/before_verifier.json');config=read(E/r['run_configuration']);taskpath=config['saved_configuration'].get('config.json',{}).get('content',{}).get('task_path');candidates=[]
if taskpath:candidates.append(Path(taskpath) if Path(taskpath).is_absolute() else ROOT/taskpath)
candidates += [Path('/home/eraser')/s/'tasks/pddl-airport-planning' for s in ['skillsbench-unified-overlay-gpt52fail39','skillsbench-unified-overlay-gpt52fail39-legacy','skillsbench-unified-overlay','skillsbench-gold-core25-overlay']]
problem=None
for task in candidates:
 if not task.is_dir() or task_digest(task)!=config['task_digest']:continue
 for p in task.rglob('problem.json'):
  if '/app/problem.json' in baseline and sha(p.read_bytes())==baseline['/app/problem.json']['sha256']:problem=p;break
 if problem:break
if problem is None:unresolved.append(dict(run=r['run'],reason='Required plan list cannot yet be byte-matched to original baseline problem.json'))
else:
 required=read(problem);required=required['tasks'] if isinstance(required,dict) and 'tasks' in required else required;assert isinstance(required,list)
 paths=[v['plan_output'] for v in required];paths=[p if p.startswith('/') else '/app/'+p for p in paths];files=[];folder=E/r['block']/r['condition']/r['run']/'recovered_original_deliveries';folder.mkdir(exist_ok=True)
 with tarfile.open(root/'evidence_capture/before_verifier.tar.gz') as archive:
  for path in paths:
   member=archive.getmember(path.lstrip('/'));assert member.isfile();raw=archive.extractfile(member).read();assert sha(raw)==metadata['changed'][path]['sha256'];out=folder/Path(path).name;out.write_bytes(raw);files.append(dict(required_output=path,output=out.relative_to(E).as_posix(),sha256=sha(raw),bytes=len(raw)))
 row=dict(run=r['run'],files=files,task_contract=r['original_task_message'],input_problem_sha256=sha(problem.read_bytes()),baseline_problem_sha256=baseline['/app/problem.json']['sha256'],source_archive_sha256=sha((root/'evidence_capture/before_verifier.tar.gz').read_bytes()),original_outcome=r['outcome'],status='original_required_delivery_files_recovered',scope='Both required plans from this same supplementary run pre-verifier snapshot. This does not substitute for its parent original run or assert plan correctness.')
 save(folder/'recovery_manifest.json',row);closures.append(row);entry=by[r['run']];entry.setdefault('previous_recovery_status',entry['status']);entry.update(status=row['status'],closure='scalar_snapshot_delivery_closures_20261216.json',next_action='No rerun for this supplementary run original plan files; historical parent remains independent.')
reg['counts']=dict(collections.Counter(r['status'] for r in reg['runs']));reg['fully_complete']=False;save(E/'notice110_recovery_registry.json',reg);save(E/'scalar_snapshot_delivery_closures_20261216.json',dict(closures=closures,unresolved=unresolved,model_calls=0,program_executions=0,scoring_calls=0));(E/'offline_recovery/tools/recover_period_and_snapshot_deliveries_20261216.py').write_bytes(Path(__file__).read_bytes());print(json.dumps(dict(closed=len(closures),unresolved=unresolved,counts=reg['counts'])))
