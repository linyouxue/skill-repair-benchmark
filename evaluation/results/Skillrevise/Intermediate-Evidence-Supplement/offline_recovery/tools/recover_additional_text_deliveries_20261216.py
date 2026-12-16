"""Recover verified complete saved source/text observations; never execute them."""
import collections,hashlib,json,re
from pathlib import Path
from extract_saved_terminal_evidence import display
D=Path('/mnt/d/project/skillrevise-handoff-experiments');E=D/'results/Intermediate-Evidence-Supplement'
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
doc=read(E/'delivery_index.json');reg=read(E/'notice110_recovery_registry.json');by={r['run']:r for r in reg['runs']};scans={sha(s['source'].encode()):s for s in read(D/'.cache/delivery-review/scan.private.json')};closed=[]
def put(folder,name,text):
 raw=text.encode();p=folder/name;p.parent.mkdir(exist_ok=True,parents=True);p.write_bytes(raw);return dict(output=p.relative_to(E).as_posix(),sha256=sha(raw),bytes=len(raw))
def save(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
for suffix in ['4a13dea4ac51','e89fef27afae','c336bef018f4']:
 r=next(r for r in doc['runs'] if r['run'].endswith(suffix));s=scans[r['source_key']];acp={t:(n,o) for n,t,o in s['acp'] if t};folder=E/r['block']/r['condition']/r['run']/'recovered_historical_outputs';folder.mkdir(exist_ok=True);files=[];proof={}
 if suffix=='4a13dea4ac51':
  call=next(t for t in s['tools'] if t[0]==20);assert call[3]['command']=='ls -lah /root/answer.txt && cat /root/answer.txt';n,obs=acp[call[1]];body=display(obs);assert body is not None
  values=re.findall(r'(?m)^-?\d+\s*$',body);assert len(values)==1;assert all(t[2]=='finish' for t in s['tools'] if t[0]>20)
  files.append(dict(required_output='/root/answer.txt',**put(folder,'answer.txt',values[0].strip()+'\n')));proof=dict(call_id=call[1],tool_line=20,acp_line=n,basis='Full successful ls/cat display of final scalar file; only finish follows',observation=put(folder,'source-observation.txt',obs))
 elif suffix=='e89fef27afae':
  call=next(t for t in s['tools'] if t[0]==51);assert call[3]['command']=="sed -n '1,120p' /opt/syzkaller/sys/linux/dev_ppdev.txt && echo '---' && sed -n '1,120p' /opt/syzkaller/sys/linux/dev_ppdev.txt.const";n,obs=acp[call[1]];body=display(obs);assert body is not None
  parts=body.replace('\r\n','\n').split('---\n');assert len(parts)==2 and all(0<len(p.splitlines())<120 for p in parts),(len(parts),[len(p.splitlines()) for p in parts]);assert all(t[2]=='finish' for t in s['tools'] if t[0]>51)
  for name,text in zip(['dev_ppdev.txt','dev_ppdev.txt.const'],parts):files.append(dict(required_output='/opt/syzkaller/sys/linux/'+name,**put(folder,name,text)))
  proof=dict(call_id=call[1],tool_line=51,acp_line=n,displayed_lines=list(map(lambda p:len(p.splitlines()),parts)),basis='Both sed ranges start at line1 and display fewer than120 lines, so both reach EOF; final source text complete, line endings normalized',observation=put(folder,'source-observation.txt',obs))
 else:
  state=read(E/r['editor_recovery']['index']);paths=['/opt/syzkaller/sys/linux/dev_ppdev.txt','/opt/syzkaller/sys/linux/dev_ppdev.txt.const'];selected=[next(f for f in state['files'] if f['original_path']==path) for path in paths]
  assert [f['line'] for f in selected]==[16,17] and all(f['basis']=='successful editor create request' for f in selected)
  assert not any(t[2]=='file_editor' and t[3].get('path') in paths for t in s['tools'] if t[0]>17)
  for f in selected:
   text=(E/f['output']).read_text();assert '***REDACTED***' not in text
   files.append(dict(required_output=f['original_path'],source_editor_state=f['output'],call_id=f['call_id'],tool_line=f['line'],**put(folder,Path(f['original_path']).name,text)))
  proof=dict(basis='Successful complete canonical creates. Reviewed all subsequent calls: source files copied out to /tmp/syz_overlay and build/inspection run there; no later canonical source editor write. Canonical make attempts fail due permissions, and final ls/head checks retain canonical files.',later_calls=[dict(line=n,call_id=tid,tool=tool,args=args,observation=acp.get(tid,(None,''))[1]) for n,tid,tool,args in s['tools'] if n>17],limit='Original source text restored, not byte-level filesystem forensics. Overlay builds are not falsely described as successful canonical-directory builds.')
 row=dict(run=r['run'],files=files,proof=proof,task_contract=r['original_task_message'],original_outcome=r['outcome'],status='historical_delivery_text_recovered',scope='Closes the required saved text/source delivery content gap only; historical score and behavior remain unchanged. No compiler, make, data analysis, model or scorer executed.')
 save(folder/'recovery_manifest.json',row);closed.append(row);entry=by[r['run']];entry.setdefault('previous_recovery_status',entry['status']);entry.update(status=row['status'],closure='additional_text_delivery_closures_20261216.json',next_action='No rerun needed to recover these original text/source outputs; retain original scoring and environment/build caveats.')
reg['counts']=dict(collections.Counter(r['status'] for r in reg['runs']));reg['fully_complete']=False;save(E/'notice110_recovery_registry.json',reg);save(E/'additional_text_delivery_closures_20261216.json',dict(closures=closed,model_calls=0,program_executions=0,scoring_calls=0));(E/'offline_recovery/tools/recover_additional_text_deliveries_20261216.py').write_bytes(Path(__file__).read_bytes());print(json.dumps(dict(closed=len(closed),counts=reg['counts'])))
