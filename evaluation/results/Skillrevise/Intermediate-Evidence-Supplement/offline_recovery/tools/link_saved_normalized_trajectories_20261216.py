"""Index already-published normalized trainer trajectories without replay."""
import hashlib,json
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments');E=D/'results/Intermediate-Evidence-Supplement'
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
audit=read(E/'remaining_original_archive_audit_20261216.json');sources=read(D/'.cache/delivery-review/sources.private.json');doc=read(E/'delivery_index.json');rows={r['run']:r for r in doc['runs'] if r['block']!='Archive'};links=[];missing=[]
for row in audit['runs']:
 for f in row['unindexed_payload_candidates']:
  assert f['relative']=='trainer/atif.json','New potential payload needs explicit review'
  r=rows[row['run']];p=Path(sources[r['source_key']])/'trainer/atif.json'
  record=dict(run=r['run'],source_key=r['source_key'],repository=dict(commit=audit['original_inventory_commit'],archive=f['archive'],member=f['member'],member_sha256=f['sha256']),kind='already_published_normalized_execution_trajectory',is_delivery_file=False)
  if p.is_file():
   b=p.read_bytes();data=json.loads(b);record.update(local_source_sha256=sha(b),root_keys=list(data),session_id=data.get('session_id'),step_count=len(data.get('steps',[])),source_metadata_present=True)
  else:record.update(source_metadata_present=False,limit='Original archive member reference verified in pinned archive inventory; local trainer file not separately retained')
  links.append(record);r['additional_normalized_trajectory']=record
  (E/r['block']/r['condition']/r['run']/'record.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
report=dict(date='2026-12-16',records=len(links),model_calls=0,program_executions=0,scoring_calls=0,links=links,limit='Normalized trajectories are execution-process evidence, not missing final output files; reference original already-published archive instead of duplicating it.')
(E/'normalized_trajectory_links_20261216.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');(E/'delivery_index.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n');(E/'offline_recovery/tools/link_saved_normalized_trajectories_20261216.py').write_bytes(Path(__file__).read_bytes())
audit['candidates_classified_as_normalized_process_records']=len(links);audit['unresolved_delivery_payload_candidates']=0
(E/'remaining_original_archive_audit_20261216.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(dict(links=len(links),local_sources=sum(r['source_metadata_present'] for r in links),schemas=[dict(run=r['run'],keys=r.get('root_keys'),steps=r.get('step_count')) for r in links[:2]])))
