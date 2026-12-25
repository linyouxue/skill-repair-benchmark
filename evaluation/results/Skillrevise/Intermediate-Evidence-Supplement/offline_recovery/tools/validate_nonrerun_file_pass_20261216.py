"""Verify recovery manifests and original-source linkage, without task scoring."""
import collections,hashlib,json,os,zipfile
from pathlib import Path
R=Path(__file__).resolve().parents[1];E=R/'results/Intermediate-Evidence-Supplement'
if os.name=='nt':E=Path('\\\\?\\'+str(E))
read=lambda p:json.loads(p.read_text(encoding='utf8'));sha=lambda b:hashlib.sha256(b).hexdigest()
report=read(E/'nonrerun_file_completion_20261216.json');reg=read(E/'notice110_recovery_registry.json');lookup={r['run']:r for r in reg['runs']};count=0;files=0
def check(value):
 global files
 if isinstance(value,list):
  for x in value:check(x)
 elif isinstance(value,dict):
  target=value.get('output') or (value.get('path') if value.get('published_sha256') else None)
  digest=value.get('published_sha256') or value.get('sha256')
  if target and digest:
   p=E/target;assert p.is_file() and not p.is_symlink(),target;b=p.read_bytes();assert sha(b)==digest,target
   if 'bytes' in value:assert len(b)==value['bytes'],target
   if p.suffix=='.xlsx':
    with zipfile.ZipFile(p) as z:assert z.testzip() is None
   files+=1
  for v in value.values():check(v)
seen=set();outputs=0
for table in report['closure_tables']:
 data=read(E/table);assert data['model_calls']==data['program_executions']==data['scoring_calls']==0
 for row in data['closures']:
  assert row['run'] not in seen;seen.add(row['run']);assert lookup[row['run']]['status']==row['status']
  check(row);count+=1
  outputs+=len(row['files']) if 'files' in row else 1
assert count==28 and outputs==46
assert report['registry_counts']==dict(collections.Counter(r['status'] for r in reg['runs']))
assert len(report['remaining'])==62 and len(reg['runs'])==110
audit=read(E/'remaining_source_location_audit_20261216.json');assert audit['checked']==62 and audit['unclassified_top_level_candidates']==audit['alternate_export_files']==0
assert len({r['run'] for r in report['remaining']})==62
print('PASS28 restored execution deliveries,46 output files,',files,'file/provenance hashes;110-row outcomes and62 bounded remaining gaps retained; no task runs')
