"""Assemble saved web sources with frozen input data; never run the web app."""
import hashlib,io,json,tarfile,urllib.request
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments');E=D/'results/Intermediate-Evidence-Supplement';R=Path('/home/eraser/skillsbench-unified-overlay-gpt52fail39/tasks/data-to-d3/environment/data');read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
row=next(r for r in read(E/'notice110_recovery_registry.json')['runs'] if r['run'].endswith('5ab39db14922'));original=next(r for r in read(E/'delivery_index.json')['runs'] if r['run']==row['run'] and r['block']!='Archive');attempt=row['attempts'][-1];arc=next(a for a in attempt['archives'] if a['path'].endswith('/before_verifier.tar.gz'));meta=read(E/next(f['path'] for f in attempt['files'] if f['path'].endswith('/before_verifier.json')));folder=E/'Ready-Without-New-Execution'/original['block']/row['run']/'assembled_web_output';folder.mkdir(exist_ok=True,parents=True);files=[]
def put(relative,b,origin):
 p=folder/relative;p.parent.mkdir(exist_ok=True,parents=True);p.write_bytes(b);files.append(dict(path=p.relative_to(E).as_posix(),sha256=sha(b),bytes=len(b),origin=origin))
with tarfile.open(E/arc['path']) as archive:
 for name in ['root/output/index.html','root/output/css/style.css','root/output/js/visualization.js']:
  m=archive.getmember(name);assert m.isfile();b=archive.extractfile(m).read();put(name.removeprefix('root/output/'),b,'already-saved source snapshot')
for p in sorted(R.rglob('*')):
 if not p.is_file() or p.is_symlink():continue
 relative=p.relative_to(R).as_posix();b=p.read_bytes();assert sha(b)==meta['files']['/root/data/'+relative]['sha256'];put('data/'+relative,b,'provided original input, hash matched to saved snapshot')
asset=D/'.cache/d3-6.7.0.min.js';url='https://cdn.jsdelivr.net/npm/d3@6.7.0/dist/d3.min.js'
if not asset.exists():
 with urllib.request.urlopen(url,timeout=30) as response:b=response.read(1024**2)
 assert b'v6.7.0' in b[:200] and len(b)>100000;asset.write_bytes(b)
b=asset.read_bytes();assert b'v6.7.0' in b[:200];put('js/d3.v6.min.js',b,'pinned static third-party dependency d3@6.7.0; fetched, not executed')
record=dict(run=row['run'],task='data-to-d3',block=original['block'],decision='no_new_execution_needed',provenance_kind='static_web_bundle_assembly',files=files,source_archive=arc['path'],supporting_dependency=dict(url=url,sha256=sha(b),not_original_scored_dependency_bytes=True),model_calls=0,task_program_executions=0,scoring_calls=0,browser_runs=0,original_score_not_replaced=True,limit='Assembled saved web source, exact frozen input copies and a pinned static library. No UI or chart correctness score is asserted; old original missing-file statement remains unchanged.')
(folder/'manifest.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n');(E/'static_d3_assembly_20261216.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n');(E/'offline_recovery/tools/assemble_saved_d3_without_execution.py').write_bytes(Path(__file__).read_bytes());print(json.dumps(dict(ready=1,files=len(files),bytes=sum(f['bytes'] for f in files),task_executions=0)))
