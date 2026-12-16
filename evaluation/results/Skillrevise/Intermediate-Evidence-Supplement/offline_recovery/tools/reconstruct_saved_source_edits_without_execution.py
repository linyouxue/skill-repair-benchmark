"""Restore literal recorded source edits from image files. Containers never start."""
import hashlib,io,json,re,shlex,subprocess,tarfile
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments');E=D/'results/Intermediate-Evidence-Supplement'
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
rows=read(E/'delivery_index.json')['runs'];scans={sha(s['source'].encode()):s for s in read(D/'.cache/delivery-review/scan.private.json')};results=[]
suffixes=['bdc0e5313cca','865e3d690923','c498279c2bec','1e85e15655a2','a098ab4c4cd1']
for suffix in suffixes:
 r=next(r for r in rows if r['run'].endswith(suffix));s=scans[r['source_key']];visual=r['task']=='fix-visual-stability';image='meeting-infra-fix-visual-stability:20261130-v1' if visual else 'bf__debug-trl-grpo:latest'
 identifier=subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',image],text=True).strip();name='skillrevise-static-source-'+suffix
 cid=subprocess.check_output(['docker','create','--pull=never','--name',name,'--network','none','--read-only',identifier],text=True).strip();assert re.fullmatch('[0-9a-f]{64}',cid)
 state={};base={};ops=[];acp={tid:o for n,tid,o in s['acp'] if tid}
 def original(path):
  b=subprocess.check_output(['docker','cp',cid+':'+path,'-'])
  with tarfile.open(fileobj=io.BytesIO(b)) as archive:
   members=archive.getmembers();assert len(members)==1 and members[0].isfile() and members[0].size<2*1024**2
   raw=archive.extractfile(members[0]).read()
  base[path]=dict(sha256=sha(raw),bytes=len(raw));return raw.decode()
 try:
  for line,tid,tool,arg in s['tools']:
   if tool=='file_editor' and arg.get('command') in ['create','str_replace']:
    path=arg['path']
    if not (path.startswith('/app/src/') if visual else path.startswith('/app/trl/')):continue
    observation=acp.get(tid,'');assert '[end of edit' in observation or 'File created successfully' in observation
    if arg['command']=='create':text=arg['file_text'];before=state.get(path,'')
    else:
     before=state[path] if path in state else original(path);old=arg['old_str'];new=arg['new_str'];assert before.count(old)==1,(path,line,'replacement not unique');text=before.replace(old,new)
    assert '***REDACTED***' not in text and '[REDACTED_SECRET]' not in text
    state[path]=text;ops.append(dict(line=line,call_id=tid,operation=arg['command'],path=path,before_sha256=sha(before.encode()),after_sha256=sha(text.encode())))
   elif visual and tool=='terminal' and arg.get('command','').startswith('mv /app/src/'):
    parts=shlex.split(arg['command']);assert len(parts)==3 and parts[0]=='mv' and parts[1] in state and parts[2].startswith('/app/src/')
    state[parts[2]]=state.pop(parts[1]);ops.append(dict(line=line,call_id=tid,operation='recorded_rename',source=parts[1],target=parts[2]))
  assert len(state)==(7 if visual else 2),(r['run'],list(state))
  folder=E/'Ready-Without-New-Execution'/r['block']/r['run']/'static_source_reconstruction';folder.mkdir(exist_ok=True,parents=True);files=[]
  for path,text in state.items():
   p=folder/path.lstrip('/');p.parent.mkdir(exist_ok=True,parents=True);raw=text.encode();p.write_bytes(raw);files.append(dict(path=p.relative_to(E).as_posix(),original_path=path,sha256=sha(raw),bytes=len(raw)))
  record=dict(run=r['run'],task=r['task'],block=r['block'],decision='no_new_execution_needed',provenance_kind='static_reconstruction_from_saved_literal_edits',baseline_image_id=identifier,baseline_files=base,files=files,recorded_operations=ops,container_started=False,model_calls=0,task_program_executions=0,scoring_calls=0,original_score_not_replaced=True,limit='Source reconstructed by exact unique recorded string edits and recorded renames on existing frozen image files. No task program, build, training, browser, agent or verifier was started. This is a separately-labeled reconstruction, not a recovered old scored filesystem dump.')
  (folder/'manifest.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n');results.append(record)
 finally:
  status=subprocess.check_output(['docker','inspect','--format','{{.State.Status}}',cid],text=True).strip();assert status=='created','Static container unexpectedly started'
  subprocess.run(['docker','rm',cid],check=True,capture_output=True)
out=dict(records=results,ready=len(results),files=sum(len(r['files']) for r in results),model_calls=0,task_program_executions=0,scoring_calls=0,containers_started=0)
(E/'static_source_reconstructions_20261216.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n');(E/'offline_recovery/tools/reconstruct_saved_source_edits_without_execution.py').write_bytes(Path(__file__).read_bytes());print(json.dumps({k:v for k,v in out.items() if k!='records'}))
