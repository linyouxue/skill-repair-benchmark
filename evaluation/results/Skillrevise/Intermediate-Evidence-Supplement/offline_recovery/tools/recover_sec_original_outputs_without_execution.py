"""Recover original answers JSON from saved observations, never recompute answers."""
import hashlib,json,re,shlex
from pathlib import Path
from extract_saved_terminal_evidence import ANSI
D=Path('/mnt/d/project/skillrevise-handoff-experiments');E=D/'results/Intermediate-Evidence-Supplement'
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
PATH='/root/answers.json';KEYS={'q1_answer','q2_answer','q3_answer','q4_answer'}

def safe_read_command(command):
 if '$' in command or '`' in command:return False
 try:
  lexer=shlex.shlex(command,posix=True,punctuation_chars=';&|<>');lexer.whitespace_split=True;tokens=list(lexer)
 except ValueError:return False
 segments=[[]]
 for t in tokens:
  if t in ['&&',';']:segments.append([])
  elif t in ['|','||','>','>>','<','&']:return False
  else:segments[-1].append(t)
 for args in segments:
  if not args:continue
  if args[0]=='cat' and args[1:]==[PATH]:continue
  if args[0]=='ls' and PATH in args and all(a==PATH or a.startswith('-') for a in args[1:]):continue
  if args[0]=='echo' and all(not x for x in args[1:]):continue
  if args[0] in ['python','python3'] and args[1:]==['-m','json.tool',PATH]:continue
  if args[0] in ['python','python3'] and len(args)==3 and args[1]=='-c' and args[2] in ["import json; json.load(open('/root/answers.json')); print('Valid JSON')","import json; print(json.load(open('/root/answers.json')))"]:continue
  return False
 return bool(tokens)

def observed_json(observation):
 if 'Result:\n' not in observation:return None
 body=ANSI.sub('',observation.split('Result:\n',1)[1]);footer=re.search(r'\n\n📁 Working directory:',body)
 if not footer:return None
 body=body[:footer.start()]
 if '[An error occurred' in body[:400]:return None
 decoder=json.JSONDecoder();found=[]
 for m in re.finditer(r'\{',body):
  try:value,end=decoder.raw_decode(body[m.start():])
  except ValueError:continue
  if isinstance(value,dict) and set(value)==KEYS:found.append((body[m.start():m.start()+end],value))
 return found[-1] if found else None

def main():
 reg=read(E/'notice110_recovery_registry.json');runs={r['run']:r for r in read(E/'delivery_index.json')['runs'] if r['block']!='Archive'}
 sources={sha(r['source'].encode()):r for r in read(D/'.cache/delivery-review/scan.private.json')};closures=[];blocked=[]
 for entry in reg['runs']:
  if not entry['run'].startswith('sec-financial-report-') or entry['status']=='original_required_item_absence_documented':continue
  r=runs[entry['run']];src=sources[r['source_key']];tools=src['tools'];acp={t:(n,o) for n,t,o in src['acp'] if t};candidates=[]
  task=(E/r['original_task_message']).read_bytes();assert b'answers.json' in task and b'/root' in task
  for n,tid,tool,args in tools:
   if tool!='terminal' or not safe_read_command(args.get('command','')):continue
   line,observation=acp.get(tid,(None,''));value=observed_json(observation)
   if value:
    text,obj=value;candidates.append(dict(line=n,call_id=tid,acp_line=line,text=text,content=obj,basis='complete JSON displayed by read-only cat/json.tool validation command',terminal_returncode=(re.search(r'Exit code: (\d+)\s*$',observation).group(1) if re.search(r'Exit code: (\d+)\s*$',observation) else None),command=args['command'],observation=observation))
  if not candidates and r.get('editor_recovery'):
   editor=read(E/r['editor_recovery']['index'])
   for f in editor['files']:
    if f['original_path']!=PATH or f['basis'] not in ['successful editor create request','complete numbered view, line-ending identity unknown']:continue
    text=(E/f['output']).read_text()
    try:obj=json.loads(text)
    except ValueError:continue
    if not isinstance(obj,dict) or set(obj)!=KEYS:continue
    candidates.append(dict(line=f['line'],call_id=f['call_id'],acp_line=f['acp_line'],text=text,content=obj,basis=f['basis'],editor_state=f['output'],command=None,observation=acp.get(f['call_id'],(None,''))[1]))
  if not candidates:blocked.append(dict(run=r['run'],reason='No complete final JSON observation'));continue
  c=max(candidates,key=lambda x:x['line']);later=[];unknown=[]
  for n,tid,tool,args in tools:
   if n<=c['line']:continue
   ok=tool in ['finish','think'] or tool=='terminal' and safe_read_command(args.get('command','')) or tool=='file_editor' and args.get('command')=='view' and args.get('path')==PATH
   later.append(dict(line=n,call_id=tid,tool=tool,arguments=args,read_only_or_finish=ok))
   if not ok:unknown.append(n)
  if unknown:blocked.append(dict(run=r['run'],reason='Unknown later mutation risk',lines=unknown));continue
  folder=E/r['block']/r['condition']/r['run']/'recovered_historical_outputs';folder.mkdir(exist_ok=True)
  raw=c['text'].encode();(folder/'answers.json').write_bytes(raw)
  (folder/'source-observation.txt').write_text(c['observation'])
  record=dict(run=r['run'],required_output=PATH,output=(folder/'answers.json').relative_to(E).as_posix(),sha256=sha(raw),bytes=len(raw),task_contract=r['original_task_message'],task_contract_sha256=sha(task),source_key=r['source_key'],call_id=c['call_id'],tool_line=c['line'],acp_line=c['acp_line'],basis=c['basis'],terminal_returncode=c.get('terminal_returncode'),source_observation=(folder/'source-observation.txt').relative_to(E).as_posix(),later_calls=later,original_outcome=r['outcome'],status='historical_delivery_text_recovered',scope='Original-run JSON text recovered from saved display/create, not independently rerun or rescored; original byte-level line endings are not certified. JSON schema checked only, not answer correctness.',model_calls=0,program_executions=0,scoring_calls=0)
  (folder/'recovery_manifest.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n');closures.append(record)
  entry.setdefault('previous_recovery_status',entry['status']);entry['status']=record['status'];entry['closure']='sec_historical_delivery_closures_20261216.json';entry['next_action']='No experiment rerun needed for the original answers.json text; preserve original grading.'
 reg['counts']=dict(__import__('collections').Counter(r['status'] for r in reg['runs']));reg['fully_complete']=False
 (E/'notice110_recovery_registry.json').write_text(json.dumps(reg,ensure_ascii=False,indent=2)+'\n')
 (E/'sec_historical_delivery_closures_20261216.json').write_text(json.dumps(dict(closures=closures,unresolved=blocked,model_calls=0,program_executions=0,scoring_calls=0),ensure_ascii=False,indent=2)+'\n')
 (E/'offline_recovery/tools/recover_sec_original_outputs_without_execution.py').write_bytes(Path(__file__).read_bytes())
 print(json.dumps(dict(closed=len(closures),unresolved=blocked,counts=reg['counts'])))

if __name__=='__main__':main()
