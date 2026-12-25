"""Extract inert saved terminal evidence. Never execute saved commands or score tasks."""
import ast,collections,hashlib,json,re,shlex
from pathlib import Path

ANSI=re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')
sha=lambda b:hashlib.sha256(b).hexdigest()
read=lambda p:json.loads(p.read_text(encoding='utf8'))

def successful(observation):
 return bool(re.search(r'Exit code: 0\s*$',observation)) and '[An error occurred' not in observation[:400]

def display(observation):
 if not successful(observation) or 'Result:\n' not in observation:return None
 body=ANSI.sub('',observation.split('Result:\n',1)[1])
 footer=re.search(r'\n\n📁 Working directory:',body)
 if not footer:return None
 body=body[:footer.start()]
 if re.search(r'\[(?:output|response).*?(?:truncated|clipped)|\.\.\.\s*\d+ more lines',body,re.I):return None
 return body

def literal_writes(command):
 """Only quoted heredocs and single-quoted printf strings; no shell evaluation."""
 out=[]
 pattern=r"(?:^|\n)\s*cat\s*>\s*(/[^\s<>;&|]+)\s*<<\s*'([A-Za-z_][A-Za-z0-9_]*)'\s*\n(.*?)\n\2(?:\n|$)"
 for match in re.finditer(pattern,command,re.S):out.append((match[1],match[3]+'\n','single-quoted heredoc'))
 # Every data argument must be single-quoted: $, backticks and regex dollars stay literal.
 match=re.match(r"^\s*printf\s+('(?:[^']*)')\s+((?:'[^']*'\s*)+)\s*>\s*(/[^\s<>;&|]+)(?:\s*(?:&&|;|$))",command,re.S)
 if match:
  fmt=shlex.split(match[1])[0];args=shlex.split(match[2]);text=None
  if fmt==r'%s\n':text=''.join(x+'\n' for x in args)
  elif fmt=='%s':text=''.join(args)
  if text is not None:out.append((match[3],text,'literal single-quoted printf'))
 return out

def python_sources(command):
 out=[]
 try:
  tokens=shlex.split(command)
  for i,t in enumerate(tokens[:-2]):
   if re.fullmatch(r'(?:.*/)?python(?:3(?:\.\d+)?)?',t) and tokens[i+1]=='-c':out.append(tokens[i+2])
 except ValueError:pass
 for m in re.finditer(r"(?:^|\n)[^\n]*\bpython(?:3(?:\.\d+)?)?\s+-?\s*<<\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?[^\n]*\n(.*?)\n\1(?:\n|$)",command,re.S):out.append(m[2]+'\n')
 return list(dict.fromkeys(out))

def main():
 import publish_meeting_results as clean
 D=Path('/mnt/d/project/skillrevise-handoff-experiments');E=D/'results/Intermediate-Evidence-Supplement'
 for env in [D/'.env.unified.local',Path('/home/eraser/skillrevise-handoff-experiments/.env.unified.local')]:
  if env.exists():
   for line in env.read_text().splitlines():
    if '=' not in line or line.lstrip().startswith('#'):continue
    k,v=line.split('=',1);v=v.strip().strip('"\'')
    if re.search('KEY|TOKEN|SECRET|PASSWORD',k) and len(v)>12 and not v.startswith(('$','<')):clean.secrets.add(v)
 def put(p,raw):
  b=clean.clean(raw)
  assert not re.search(rb'-----BEGIN (?:OPENSSH |RSA )?PRIVATE KEY',b)
  p.parent.mkdir(exist_ok=True,parents=True)
  if not p.exists() or p.read_bytes()!=b:p.write_bytes(b)
  return dict(path=p.relative_to(E).as_posix(),source_sha256=sha(raw),published_sha256=sha(b),bytes=len(b))
 def save(p,obj):put(p,(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode())
 doc=read(E/'delivery_index.json');sources={sha(s['source'].encode()):s for s in read(D/'.cache/delivery-review/scan.private.json')}
 rows=[]
 for r in doc['runs']:
  if r['block']=='Archive':continue
  s=sources[r['source_key']];root=Path(s['source']);acp={tid:(line,text) for line,tid,text in s.get('acp',[]) if tid}
  target=E/r['block']/r['condition']/r['run']/'saved_terminal_evidence';events=[];matches=[]
  for line,tid,tool,arg in s.get('tools',[]):
   if tool!='terminal' or not isinstance(arg.get('command'),str):continue
   cmd=arg['command'];al,observation=acp.get(tid,(None,''));writes=literal_writes(cmd);programs=python_sources(cmd)
   cat=re.fullmatch(r'\s*cat\s+(?:--\s+)?(/[^\s;&|<>]+)\s*',cmd)
   body=display(observation) if cat else None
   if not writes and not programs and body is None:continue
   key=f'{line:05d}-'+sha(tid.encode())[:10];item=dict(tool_line=line,acp_line=al,call_id=tid,successful_terminal_return=successful(observation),files=[],literal_writes=[],read=None,programs=[])
   item['files'].append(put(target/(key+'-command.txt'),cmd.encode()))
   item['files'].append(put(target/(key+'-observation.txt'),observation.encode()))
   # Failed commands still retain proposed code, but not a successfully written artifact claim.
   for i,(path,text,basis) in enumerate(writes):
    f=put(target/(key+f'-write-{i}.txt'),text.encode());item['literal_writes'].append(dict(original_path=path,basis=basis,terminal_return_success=successful(observation),file=f,scope='saved command literal; no execution; terminal return status alone does not certify this file was written or its terminal state'))
   for i,code in enumerate(programs):
    try:ast.parse(code);syntax='AST parsed only'
    except SyntaxError:syntax='historical text retained; not parseable'
    f=put(target/(key+f'-python-{i}.txt'),code.encode());item['programs'].append(dict(file=f,syntax=syntax,scope='inert historical command source, never executed during extraction'))
   if body is not None:
    f=put(target/(key+'-read.txt'),body.encode());item['read']=dict(original_path=cat[1],file=f,scope='complete terminal cat display; line endings and original byte identity not assumed')
    for original in r['files']:
     if original['kind']=='input_or_reference':continue
     p=root/original['path']
     if not p.is_file() or p.is_symlink() or p.stat().st_size>5*1024**2:continue
     raw=p.read_bytes()
     try:text=raw.decode('utf8')
     except UnicodeDecodeError:continue
     if text.replace('\r\n','\n').rstrip('\n')!=body.replace('\r\n','\n').rstrip('\n'):continue
     if not body.strip():continue
     copied=put(target/(key+'-saved-original-'+sha(original['path'].encode())[:10]+'.txt'),raw)
     matches.append(dict(original_path=cat[1],saved_path=original['path'],saved_kind=original['kind'],saved_sha256=sha(raw),repository=original.get('repository'),display_call_id=tid,tool_line=line,acp_line=al,saved_original_copy=copied,basis='same-run saved file text equals successful complete cat display after CRLF/trailing-newline normalization',limit='Exact saved bytes are preserved separately; not proof all task deliverables exist or all output file types are covered.'))
   events.append(item)
  if not events:continue
  obj=dict(block=r['block'],condition=r['condition'],run=r['run'],source_key=r['source_key'],trajectory=r.get('evidence_links',{}).get('execution'),events=events,saved_file_display_matches=matches,model_calls=0,program_executions=0,scoring_calls=0)
  index=target/'index.json';save(index,obj);r['nonexecuting_terminal_extraction']=index.relative_to(E).as_posix();save(target.parent/'record.json',r)
  rows.append(dict(run=r['run'],block=r['block'],condition=r['condition'],index=r['nonexecuting_terminal_extraction'],events=len(events),literal_writes=sum(len(x['literal_writes']) for x in events),successful_literal_writes=sum(w['terminal_return_success'] for x in events for w in x['literal_writes']),python_sources=sum(len(x['programs']) for x in events),complete_cat_displays=sum(x['read'] is not None for x in events),saved_file_display_matches=len(matches)))
 save(E/'delivery_index.json',doc)
 summary=dict(date='2026-12-16',model_calls=0,program_executions=0,scoring_calls=0,counts={k:sum(r[k] for r in rows) for k in ['events','literal_writes','successful_literal_writes','python_sources','complete_cat_displays','saved_file_display_matches']},runs=rows)
 summary['counts']['runs']=len(rows);save(E/'saved_terminal_extraction_20261216.json',summary)
 pending=read(E/'notice110_recovery_registry.json');byrun={r['run']:r for r in rows};coverage=[]
 for r in pending['runs']:
  x=byrun.get(r['run']);coverage.append(dict(run=r['run'],prior_status=r['status'],new_saved_terminal_evidence=x,fully_accepted=False,limit='This is extraction coverage, not an automatic task-completion verdict.'))
 save(E/'notice110_existing_file_additions_20261216.json',dict(model_calls=0,program_executions=0,scoring_calls=0,obligations=110,with_new_terminal_extraction=sum(x['new_saved_terminal_evidence'] is not None for x in coverage),runs=coverage))
 put(E/'offline_recovery/tools/extract_saved_terminal_evidence.py',Path(__file__).read_bytes())
 print(json.dumps(summary['counts']))

if __name__=='__main__':main()
