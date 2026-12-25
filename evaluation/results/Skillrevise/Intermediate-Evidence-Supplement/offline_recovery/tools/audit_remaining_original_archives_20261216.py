"""Search saved archive member inventories for overlooked same-run payloads."""
import collections,hashlib,json,os
from pathlib import Path
R=Path(__file__).resolve().parents[1];E=R/'results/Intermediate-Evidence-Supplement'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
data=read(R/'.cache/delivery-review/archive.json');archives=data['archives'];reg=read(E/'notice110_recovery_registry.json');runs={r['run']:r for r in read(E/'delivery_index.json')['runs'] if r['block']!='Archive'}
states={'blocked_or_partial','historical_program_attempts_completed','editor_states_materialized_independent_snapshot','patches_applied_to_pinned_image_project'}
known_metadata={'benchmark_result.json','result.json','config.json','executor_request.json','prompts.json','timing.json','results.jsonl','rewards.jsonl','actual_image_identity.json','command.json','run_metadata.json','method_result.json'}
out=[]
for entry in reg['runs']:
 if entry['status'] not in states:continue
 r=runs[entry['run']];scopes=collections.defaultdict(set);known={f['path'] for f in r['files']}
 for f in r['files']:
  repo=f.get('repository') or {};name=repo.get('archive');member=repo.get('member')
  if name in archives and member and member.endswith(f['path']):scopes[name].add(member[:-len(f['path'])])
 for name,arc in archives.items():
  if r['run'] in Path(name).name:scopes[name].add('')
  for member in arc['files']:
   parts=member.split('/')
   if r['run'] in parts:scopes[name].add('/'.join(parts[:parts.index(r['run'])+1])+'/');break
 candidates=[];scanned=0
 for name,prefixes in scopes.items():
  arc=archives[name]
  for member,digest in arc['files'].items():
   for prefix in prefixes:
    if not member.startswith(prefix):continue
    relative=member[len(prefix):]
    if not relative:continue
    scanned+=1
    if relative in known or relative in known_metadata:continue
    if relative.split('/')[0] in ['inputs','skills','agent','trajectory','tasks','prompts','bundle_candidates','snapshots','requests','llm_requests']:continue
    if Path(relative).suffix in ['.json','.csv','.tsv','.xlsx','.pptx','.pdf','.obj','.npy','.npz','.patch','.diff','.py','.scala','.js','.mjs','.html','.txt']:
     candidates.append(dict(archive=name,member=member,relative=relative,sha256=digest))
 out.append(dict(run=r['run'],matched_archives=len(scopes),scanned_members=scanned,unindexed_payload_candidates=candidates))
report=dict(date='2026-12-16',original_inventory_commit=data['commit'],inventory_sha256=hashlib.sha256((R/'.cache/delivery-review/archive.json').read_bytes()).hexdigest(),archive_count=len(archives),checked_runs=len(out),runs_with_archive_matches=sum(r['matched_archives']>0 for r in out),unindexed_payload_candidates=sum(len(r['unindexed_payload_candidates']) for r in out),model_calls=0,program_executions=0,scoring_calls=0,runs=out,limit='Read-only search of known original archive inventories, exact run IDs or saved per-file archive roots only. Candidate presence is not assumed to be an original final output.')
(E/'remaining_original_archive_audit_20261216.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8');(E/'offline_recovery/tools/audit_remaining_original_archives_20261216.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps({k:v for k,v in report.items() if k not in ['runs','limit']}));print('candidates',[(r['run'],f['relative']) for r in out for f in r['unindexed_payload_candidates']][:30])
