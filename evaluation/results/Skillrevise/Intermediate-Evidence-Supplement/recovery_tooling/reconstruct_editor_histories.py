"""Conservatively reconstruct saved editor states. Never execute tool commands."""
import ast,collections,hashlib,json,re,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
D=ROOT/'results/Intermediate-Evidence-Supplement'
if os.name=='nt':D=Path('\\\\?\\'+str(D))
read=lambda p:json.loads(p.read_text(encoding='utf8'))
sha=lambda b:hashlib.sha256(b).hexdigest()
doc=read(D/'delivery_index.json');scan=read(ROOT/'.cache/delivery-review/scan.private.json')
bykey={sha(r['source'].encode()):r for r in scan}
summary=[]
for r in doc['runs']:
 if r['block']=='Archive':continue
 s=bykey[r['source_key']];acp={t:(i,o) for i,t,o in s.get('acp',[]) if t}
 states={};failures=[];events=[]
 tools=s.get('tools',[])
 for order,(line,tid,tool,arg) in enumerate(tools):
  if tool!='file_editor' or not arg.get('path'):continue
  path=arg['path'];cmd=arg.get('command');i,result=acp.get(tid,(None,''))
  if not i or re.search(r'\[An error occurred|Error:|ERROR:|does not exist|not found|not unique',result):continue
  old=states.get(path);text=None;basis=None
  if cmd=='create' and isinstance(arg.get('file_text'),str) and '[end of edit' in result:
   text=arg['file_text'];basis='successful editor create request'
  elif cmd=='view' and not arg.get('view_range') and not re.search('truncated|clipped|omitted',result,re.I):
   rows=re.findall(r'(?m)^\s*(\d+)\t(.*)$',result)
   if rows and [int(n) for n,v in rows]==list(range(1,len(rows)+1)):
    text='\n'.join(v for n,v in rows);basis='complete numbered view, line-ending identity unknown'
  elif cmd=='str_replace' and old and '[end of edit' in result:
   before=arg.get('old_str');after=arg.get('new_str')
   if isinstance(before,str) and before and isinstance(after,str) and old['text'].count(before)==1:
    text=old['text'].replace(before,after);basis='unique replacement on prior recovered state'
   else:failures.append(dict(path=path,line=line,reason='replacement base not exactly unique'));states.pop(path,None)
  elif cmd=='insert' and old and '[end of edit' in result:
   n=arg.get('insert_line');insert=arg.get('new_str');lines=old['text'].split('\n')
   if isinstance(n,int) and 0<=n<=len(lines) and isinstance(insert,str):
    text='\n'.join(lines[:n]+[insert]+lines[n:]);basis='insert on recovered state; byte identity not certified'
  if text is not None:
   if re.search(r'sk-[A-Za-z0-9_-]{24,}|AKIA[A-Z0-9]{16}|-----BEGIN .*PRIVATE KEY',text):
    failures.append(dict(path=path,line=line,reason='credential pattern; content not exported'));continue
   states[path]=dict(text=text,line=line,acp_line=i,call_id=tid,order=order,basis=basis)
 for path,state in states.items():
  text=state.pop('text');order=state.pop('order');b=text.encode()
  # Content stored as inert .txt, original path only in manifest.
  name=sha(path.encode())[:20]+'.txt'
  folder=D/r['block']/r['condition']/r['run']/'recovered_editor_states'
  folder.mkdir(exist_ok=True,parents=True)
  (folder/name).write_bytes(b)
  mentions=[dict(line=j,call_id=t) for j,t,k,v in tools[order+1:] if k=='terminal' and (path in str(v.get('command','')) or Path(path).name in str(v.get('command','')))]
  syntax=None
  if path.endswith('.py'):
   try:ast.parse(text);syntax='AST parsed, not executed'
   except SyntaxError:syntax='not parseable: retained as historical text'
  events.append(dict(original_path=path,output=(folder/name).relative_to(D).as_posix(),sha256=sha(b),bytes=len(b),**state,later_terminal_references=mentions,validation=syntax,scope='state at this editor operation, NOT independently certified final scored artifact'))
 if events or failures:
  report=dict(run=r['run'],files=events,unresolved=failures,trajectory=r['evidence_links']['execution'])
  folder=D/r['block']/r['condition']/r['run'];(folder/'editor_state_index.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
  r['editor_recovery']=dict(index=(folder/'editor_state_index.json').relative_to(D).as_posix(),states=len(events),unresolved=len(failures))
  (folder/'record.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
  summary.append(dict(batch=r['block'],run=r['run'],states=len(events),unresolved=len(failures),later_shell_mentions=sum(bool(e['later_terminal_references']) for e in events)))
(D/'delivery_index.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
(D/'editor_recovery_summary.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf8')
print('runs',len(summary),'states',sum(r['states'] for r in summary),'unresolved',sum(r['unresolved'] for r in summary))
