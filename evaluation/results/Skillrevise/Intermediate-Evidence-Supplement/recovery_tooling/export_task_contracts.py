"""Copy historical user task messages, sanitized; no inferred requirements."""
import hashlib,json,re
from pathlib import Path
import publish_meeting_results as ex
D=Path('/mnt/d/project/skillrevise-handoff-experiments');out=D/'results/Intermediate-Evidence-Supplement'
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
sources=read(D/'.cache/delivery-review/sources.private.json');doc=read(out/'delivery_index.json');rows=[]
for env in [D/'.env.unified.local',Path('/home/eraser/skillrevise-handoff-experiments/.env.unified.local')]:
 if env.exists():
  for l in env.read_text().splitlines():
   if '=' in l and not l.lstrip().startswith('#'):
    k,v=l.split('=',1);v=v.strip().strip('"\'')
    if re.search('KEY|TOKEN|SECRET|PASSWORD',k) and len(v)>12 and not v.startswith(('$','<')):ex.secrets.add(v)
for r in doc['runs']:
 if r['block']=='Archive':continue
 p=Path(sources[r['source_key']]);f=p/'trajectory/acp_trajectory.jsonl'
 if not f.exists():f=p/'agent/acp_trajectory.jsonl'
 texts=[];lines=[]
 with f.open() as stream:
  for n,l in enumerate(stream,1):
   v=json.loads(l)
   if v.get('type')=='user_message' and v.get('text'):texts.append(v['text']);lines.append(n)
   if n>20:break
 folder=out/r['block']/r['condition']/r['run']
 b=ex.clean(('\n\n'.join(texts)).encode())
 (folder/'original_task_message.txt').write_bytes(b)
 row=dict(run=r['run'],file=(folder/'original_task_message.txt').relative_to(out).as_posix(),sha256=sha(b),source_lines=lines,source_sha256=sha(f.read_bytes()),status='saved_user_message' if texts else 'not_recovered',limit='Historical task message only; not a generated interpretation or certification of every deliverable.')
 (folder/'task_contract_source.json').write_text(json.dumps(row,indent=2)+'\n');rows.append(row)
 r['original_task_message']=row['file'];(folder/'record.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
(out/'delivery_index.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n')
(out/'task_contract_index.json').write_text(json.dumps(rows,indent=2)+'\n')
print('task messages',sum(r['status']=='saved_user_message' for r in rows),'/',len(rows))
