"""Read-only coverage of remaining original roots, not a replay plan."""
import collections,hashlib,json,re
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments');E=D/'results/Intermediate-Evidence-Supplement'
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
reg=read(E/'notice110_recovery_registry.json');rows={r['run']:r for r in read(E/'delivery_index.json')['runs'] if r['block']!='Archive'};sources=read(D/'.cache/delivery-review/sources.private.json')
states={'blocked_or_partial','historical_program_attempts_completed','editor_states_materialized_independent_snapshot','patches_applied_to_pinned_image_project'}
known={'benchmark_result.json','result.json','config.json','executor_request.json','prompts.json','timing.json','results.jsonl','rewards.jsonl','actual_image_identity.json','task-metadata.json','metadata.json','run_selection.json','verifier_proxy.json'}
inventory=[]
for item in reg['runs']:
 if item['status'] not in states:continue
 r=rows[item['run']];root=Path(sources[r['source_key']]);direct=[];candidates=[];alternates=[]
 for p in sorted(root.iterdir()):
  if p.is_symlink():continue
  if p.is_file():
   if p.name.startswith('.') or re.search(r'credential|secret|password|api.?key|token',p.name,re.I):continue
   record=dict(path=p.name,bytes=p.stat().st_size,known_metadata=p.name in known);direct.append(record)
   if p.name not in known and p.suffix in ['.pdf','.xlsx','.pptx','.csv','.obj','.zip','.gz','.patch','.diff','.py','.js','.md','.txt','.json']:
    if p.stat().st_size<50*1024**2:record['sha256']=sha(p.read_bytes())
    candidates.append(record)
  elif p.name in ['workspace','final','downloaded_files','downloads','exported_files','saved_outputs']:
   found=[dict(path=q.relative_to(root).as_posix(),bytes=q.stat().st_size) for q in p.rglob('*') if q.is_file() and not q.is_symlink() and not q.name.startswith('.') and not re.search(r'credential|secret|password|api.?key|token',q.name,re.I)]
   alternates.extend(found)
 inventory.append(dict(run=r['run'],block=r['block'],condition=r['condition'],status=item['status'],source_key=r['source_key'],direct_files=direct,unclassified_top_level_candidates=candidates,alternate_exports=alternates,already_indexed_original_files=len(r['files']),saved_terminal_evidence=r.get('nonexecuting_terminal_extraction'),saved_editor_evidence=r.get('editor_recovery'),existing_independent_attempts=[dict(phase=a['phase'],state=a['state'],receipt=a['receipt'],archives=a['archives'],program_returncodes=a['program_returncodes']) for a in item['attempts']],task_contract=r['original_task_message']))
out=dict(date='2026-12-16',checked=len(inventory),model_calls=0,program_executions=0,scoring_calls=0,unclassified_top_level_candidates=sum(len(r['unclassified_top_level_candidates']) for r in inventory),alternate_export_files=sum(len(r['alternate_exports']) for r in inventory),limits=['This covers the scoped saved original run roots plus their already-indexed verifier/artifacts/output trees and explicit alternate-export folders. It is not a claim that no copy could exist anywhere.', 'Independent recovery archive contents are not original scored files. Missing original bytes cannot be retroactively created by a new model run.'],runs=inventory)
(E/'remaining_source_location_audit_20261216.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n');(E/'offline_recovery/tools/audit_remaining_source_locations_20261216.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps({k:v for k,v in out.items() if k not in ['runs','limits']}));print('candidate file names',[(r['run'],f['path']) for r in inventory for f in r['unclassified_top_level_candidates']]);print('alternate locations',[(r['run'],f['path']) for r in inventory for f in r['alternate_exports']])
