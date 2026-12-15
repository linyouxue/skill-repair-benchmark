"""Fetch exact original verifier bytes at the existing pinned source commit."""
import concurrent.futures,hashlib,json,urllib.request,urllib.error
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments');OUT=D/'runs/notice-published13-verifiers-20261215';OUT.mkdir(exist_ok=True,parents=True)
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
sources=read(D/'data/opus47-extension13-20261128/verified_files.json')
limit=read(D/'results/Intermediate-Evidence-Supplement/scoring_provenance_limits.json')
targets=[]
for r in limit:
 if not r['status'].startswith('published'):continue
 rid=r['run'];matches=[x for x in sources if rid in x['remote'] and x['remote'].endswith('/benchmark_result.json')];assert len(matches)==1,rid
 src=matches[0];base=src['remote'].rsplit('/',1)[0]
 for file in ['ctrf.json','test-stdout.txt','reward.txt','pytest_output.txt','accuracy.json','compression_report.json']:
  path=base+'/verifier/'+file;url='https://raw.githubusercontent.com/'+src['repo']+'/'+src['commit']+'/'+path
  targets.append(dict(run=rid,repository=src['repo'],commit=src['commit'],path=path,url=url,file=file))
def fetch(item):
 folder=OUT/item['run'];folder.mkdir(exist_ok=True)
 target=folder/item['file'];record=dict(item)
 if target.exists():b=target.read_bytes();record['http_status']='already_downloaded'
 else:
  try:
   with urllib.request.urlopen(item['url'],timeout=45) as response:b=response.read();record['http_status']=response.status
  except urllib.error.HTTPError as e:record.update(http_status=e.code,downloaded=False);return record
  except Exception as e:record.update(error=type(e).__name__+': '+str(e),downloaded=False);return record
  target.write_bytes(b)
 record.update(downloaded=True,sha256=sha(b),bytes=len(b),local=str(target.relative_to(D)))
 if item['file'].endswith('.json'):
  data=json.loads(b)
  if item['file']=='ctrf.json':record['original_summary']=data['results']['summary']
 return record
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:records=list(pool.map(fetch,targets))
(OUT/'download_receipts.json').write_text(json.dumps(records,indent=2)+'\n')
good={r['run'] for r in records if r['downloaded'] and r['file']=='ctrf.json'}
print('Original CTRF restored',len(good),'/13; byte-exact pinned source, no grader/model calls',flush=True)
print('Files',sum(r['downloaded'] for r in records),'missing/failed',sum(not r['downloaded'] for r in records),flush=True)
