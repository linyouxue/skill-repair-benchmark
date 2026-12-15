"""Reference exact original published grades, keeping binary outcome separate."""
import collections,hashlib,json,re,shutil
from pathlib import Path
R=Path(__file__).resolve().parents[1];E=R/'results/Intermediate-Evidence-Supplement'
read=lambda p:json.loads(p.read_text(encoding='utf8'));sha=lambda b:hashlib.sha256(b).hexdigest()
receipts=read(R/'runs/notice-published13-verifiers-20261215/download_receipts.json');doc=read(E/'delivery_index.json')
index=[]
for r in doc['runs']:
 files=[f for f in receipts if f['run']==r['run'] and f['downloaded']]
 if not files:continue
 folder=E/r['block']/r['condition']/r['run'];restored=[]
 for f in files:
  local=R/f['local'];b=local.read_bytes();assert sha(b)==f['sha256']
  ref=dict(repository=f['repository'],git_ref=f['commit'],git_path=f['path'],url='https://github.com/'+f['repository']+'/blob/'+f['commit']+'/'+f['path'])
  item=dict(path='verifier/'+f['file'],size=len(b),sha256=f['sha256'],kind='scoring',repository=ref,origin='same_run_original_from_pinned_public_commit')
  r['files']=[x for x in r['files'] if x['path']!=item['path']];r['files'].append(item);restored.append(dict(**f,repository_reference=ref))
  if f['file']=='ctrf.json':r['tests']=f['original_summary']
 row=dict(run=r['run'],status='original_itemized_verifier_recovered',original_binary_outcome=r['outcome'],source_files=restored,limit='Raw verifier checks/reward and imported binary task outcome are different quantities. Do not replace imported historical outcome with test-pass ratio.')
 reward=next(f for f in files if f['file']=='reward.txt');row['original_reward_text']=(R/reward['local']).read_text().strip()
 if not any(f['file']=='ctrf.json' for f in files):
  stdout=next(f for f in files if f['file']=='test-stdout.txt');text=(R/stdout['local']).read_text()
  row['original_text_checks']=[l.strip() for l in text.splitlines() if re.match(r'\s*(?:PASS:|FAIL:|PASSED |FAILED |REWARD=|Reward:|=+ .*passed)',l)]
  assert row['original_text_checks'],'No detail for custom non-CTRF verifier'
 r['original_scoring_recovery']=(folder/'original_verifier_recovery_manifest.json').relative_to(E).as_posix()
 r['evidence_links']['score']=[f['repository'] for f in r['files'] if f['kind']=='scoring' and f['repository']]
 (folder/'original_verifier_recovery_manifest.json').write_text(json.dumps(row,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 # Keep prior provenance-limit file as a clearly superseded record, not a live missing claim.
 if r.get('scoring_limit'):
  p=E/r['scoring_limit'];old=read(p);old.update(status='resolved_original_public_verifier_recovered',supersedes_status=old.get('status'),recovery_manifest=r['original_scoring_recovery']);p.write_text(json.dumps(old,indent=2)+'\n',encoding='utf8')
 (folder/'record.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf8');index.append(row)
assert len(index)==13
(E/'original_baseline_scoring_recovery.json').write_text(json.dumps(index,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
limits=read(E/'scoring_provenance_limits.json')
for r in limits:
 if any(x['run']==r['run'] for x in index):r.update(status='resolved_original_public_verifier_recovered',resolution='original_baseline_scoring_recovery.json')
(E/'scoring_provenance_limits.json').write_text(json.dumps(limits,indent=2)+'\n',encoding='utf8')
(E/'delivery_index.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
print('Restored original detailed verifier evidence 13/13; historical outcomes unchanged')
