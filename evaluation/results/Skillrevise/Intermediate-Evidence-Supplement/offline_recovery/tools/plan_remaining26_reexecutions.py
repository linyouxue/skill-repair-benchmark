"""Read-only inventory of fixed source replay candidates, not a program executor."""
import ast, hashlib,json,re,shlex
from pathlib import Path
from extract_saved_terminal_evidence import python_sources
D=Path('/mnt/d/project/skillrevise-handoff-experiments');E=D/'results/Intermediate-Evidence-Supplement';OUT=D/'runs/remaining26-reexecution-20261216-r1'
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
rows=read(E/'remaining62_action_matrix_20261216.json')['records'];scans={sha(s['source'].encode()):s for s in read(D/'.cache/delivery-review/scan.private.json')};dr={r['run']:r for r in read(E/'delivery_index.json')['runs'] if r['block']!='Archive'}
routes={r['run_id']:r for r in read(Path('/home/eraser/skillrevise-handoff-experiments/runs/notification-completion-20261214/replay_routes.json'))}
records=[]
for row in rows:
 if row['action_class']=='no_new_execution':continue
 r=dr[row['run']];s=scans[r['source_key']];commands=[]
 for line,tid,tool,arg in s.get('tools',[]):
  if tool!='terminal':continue
  cmd=arg.get('command','');codes=python_sources(cmd)
  commands.append(dict(line=line,call_id=tid,command=cmd,python_sources=codes))
 record=dict(run=r['run'],task=r['task'],block=r['block'],action_class=row['action_class'],source_key=r['source_key'],source=s['source'],route=routes.get(r['run'],{}).get('route'),commands=commands,files=row.get('newly_extracted_saved_inputs',[]),editor_recovery=r.get('editor_recovery'),source_outcome=r['outcome'])
 records.append(record)
 print(r['task'],r['run'][-12:],'ROUTE',bool(record['route']),'CREATES',[(x.get('original_path'),x['bytes']) for x in record['files'] if x.get('original_path')],flush=True)
 for cmd in commands:
  if cmd['python_sources'] or re.search(r'python|mvn|gradle|simpo|npm|pytest',cmd['command']):print(' ',cmd['line'],cmd['command'].splitlines()[0][:220],'python_literals',len(cmd['python_sources']))
OUT.mkdir(parents=True,exist_ok=True);(OUT/'private_plan.json').write_text(json.dumps(records,ensure_ascii=False,indent=2)+'\n')
