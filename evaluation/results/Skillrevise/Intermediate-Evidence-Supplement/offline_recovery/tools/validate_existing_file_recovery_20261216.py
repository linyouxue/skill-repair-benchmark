"""Read-only verification of extracted text, hashes and saved round binding."""
import hashlib,json,tarfile
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments');E=D/'results/Intermediate-Evidence-Supplement'
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
summary=read(E/'saved_terminal_extraction_20261216.json');counts={k:0 for k in summary['counts'] if k!='runs'};files=0
for r in summary['runs']:
 obj=read(E/r['index']);assert obj['run']==r['run'];assert obj['model_calls']==obj['program_executions']==obj['scoring_calls']==0
 for event in obj['events']:
  items=event['files']+[x['file'] for x in event['literal_writes']]+[x['file'] for x in event['programs']]+([event['read']['file']] if event['read'] else [])
  for f in items:
   p=E/f['path'];assert p.is_file() and not p.is_symlink();b=p.read_bytes();assert sha(b)==f['published_sha256'] and len(b)==f['bytes'];files+=1
 for match in obj['saved_file_display_matches']:
  f=match['saved_original_copy'];b=(E/f['path']).read_bytes();assert sha(b)==f['published_sha256']
 for k in counts:counts[k]+=r[k]
assert counts=={k:v for k,v in summary['counts'].items() if k!='runs'}
rows=read(E/'round_crosswalk.json');identity=read(E/'saved_round_identity_recovery_20261216.json');assert len(rows)==395
for row in rows:
 for path in row['evidence']:assert (E/path).is_file(),path
 if row.get('saved_result_identity'):
  proof=row['saved_result_identity'];p=Path(proof['path']);b=p.read_bytes();assert sha(b)==proof['source_sha256'];obj=json.loads(b)
  assert obj['rollout_id']==row['run_id'] and obj['task_id']==row['task']
for r in identity['archive_records']:
 obj=read(E/r['record']);assert obj['existing_archive_record']['source_key']==r['source_key']
 package=obj['saved_skill_package'];assert sha((E/package['path']).read_bytes())==package['sha256']
 with tarfile.open(E/package['path']) as archive:
  assert [m.name for m in archive]==[m['member'] for m in package['members']]
  for m in package['members']:
   member=archive.getmember(m['member']);assert member.isfile() and '..' not in Path(member.name).parts
   raw=archive.extractfile(member).read();assert sha(raw)==m['published_sha256'] and len(raw)==m['bytes']
assert sum(bool(r['evidence']) for r in rows)==identity['linked_rows']==395
assert len(identity['score_alignment_warnings'])==2
closure=read(E/'existing_file_delivery_closures_20261216.json');assert len(closure)==1
assert closure[0]['file']['saved_sha256']=='09e0478b183ec6b27668fe0abcfdb03bc50ba143c50fded67e89fcc2780f0ab4'
print('PASS',len(summary['runs']),'extraction rows;',files,'text hash checks; 395/395 round rows linked, 2 preserved score-field warnings; one original delivery-file gap closed; no experiment executions')
