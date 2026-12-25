"""Four fixed frozen-Skill full workspace reproductions, serial and guarded."""
import json,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import resume_meeting_after_disk_cleanup as guard
D=Path('/mnt/d/project/skillrevise-handoff-experiments');ROOT=Path('/home/eraser/skillrevise-handoff-experiments')
attempt=sys.argv[1] if len(sys.argv)>1 else 'r1'
assert attempt in ['r1','r2','r3']
OUT=D/('runs/notice-google-full-workspaces-20261215'+('' if attempt=='r1' else '-'+attempt));OUT.mkdir(parents=True,exist_ok=True)
read=lambda p:json.loads(p.read_text())
sources=read(D/'.cache/delivery-review/sources.private.json')
rows=read(D/'results/Intermediate-Evidence-Supplement/delivery_index.json')['runs']
suffixes=['c3a4b25b6001','36eb4a042541','4dc3b901f9ca','0a75ed6002fc']
plan=[]
for suffix in suffixes:
 r=next(r for r in rows if r['run'].endswith(suffix));plan.append(dict(source=sources[r['source_key']],source_run=r['run'],source_outcome=r['outcome'],target=str(OUT/r['run'])))
if (OUT/'plan.json').exists():assert read(OUT/'plan.json')==plan
else:(OUT/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
records=[]
for i,row in enumerate(plan,1):
 target=Path(row['target'])
 if target.exists():
  if (target/'result.json').exists():print('RETAIN',row['source_run'],flush=True);records.append(dict(**row,state='retained_completed'));continue
  raise RuntimeError('Partial attempt retained; explicit infrastructure review required: '+str(target))
 print('FULL WORKSPACE',i,'/4',row['source_run'],flush=True)
 key='notice-google-full-20261215-'+attempt+'-'+row['source_run'][-12:]
 command=['bash',str(D/'scripts/run_notification_evidence_worker.sh'),'opus','replay','--source-run',row['source'],'--output-root',str(OUT)]
 guard.run(key,command)
 if not (target/'result.json').exists():raise RuntimeError('No result; inspect immutable guard receipt '+key)
 result=read(target/'result.json')['result']
 records.append(dict(**row,state='completed' if result.get('execution_ok') else 'quarantined',new_result=result))
 (OUT/'index.json').write_text(json.dumps(records,indent=2)+'\n')
 if not result.get('execution_ok'):raise RuntimeError('Infrastructure/unscored replay retained; queue stops, not score-resampled')
 print('WORKSPACE DONE',i,'reward',result.get('reward'),flush=True)
print('FOUR WORKSPACE REPRODUCTIONS ENDED; original selection and scores unchanged',flush=True)
