"""Restore two saved layouts from immutable input URLs; no classification/agent."""
import csv,hashlib,io,json,os,re,shutil,time,urllib.request
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments');E=D/'results/Intermediate-Evidence-Supplement';BASE=Path('/home/eraser/skillsbench-unified-overlay-gpt52fail39/tasks/organize-messy-files/environment');OUT=D/'runs/static-layout-recovery-20261216';OUT.mkdir(exist_ok=True,parents=True);CORPUS=OUT/'input_corpus';CORPUS.mkdir(exist_ok=True)
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
rows=read(E/'delivery_index.json')['runs'];sources=read(D/'.cache/delivery-review/sources.private.json');urls=list(dict.fromkeys(re.findall(r'https://arxiv\.org/pdf/[0-9.]+v\d+\.pdf',(BASE/'Dockerfile').read_text())));assert len(urls)==100
refs={Path(url).name:dict(url=url) for url in urls}
def save(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
for name in ['DAMOP.pptx','paper_file_1.docx','paper_file_2.docx']:
 b=(BASE/name).read_bytes();(CORPUS/name).write_bytes(b);refs[name]=dict(source='provided original task environment',sha256=sha(b))
errors=[];started=time.monotonic();last_request=0
for i,url in enumerate(urls,1):
 path=CORPUS/Path(url).name
 if path.exists() and path.read_bytes().startswith(b'%PDF'):continue
 if shutil.disk_usage(D).free<10*1024**3:errors.append('D disk reserve reached');break
 if time.monotonic()-started>900:errors.append('Input retrieval15min budget reached');break
 gap=3.1-(time.monotonic()-last_request)
 if gap>0:time.sleep(gap)
 last_request=time.monotonic()
 try:
  request=urllib.request.Request(url,headers={'User-Agent':'SkillRevise-evidence-recovery/1.0'})
  with urllib.request.urlopen(request,timeout=30) as response:b=response.read(50*1024**2+1)
  assert len(b)<=50*1024**2 and b.startswith(b'%PDF'),'Not a valid bounded PDF payload'
  path.write_bytes(b);print('INPUT',i,'/100',path.name,len(b),flush=True)
 except Exception as ex:
  errors.append(dict(url=url,error=type(ex).__name__+': '+str(ex)));print('INPUT BLOCKED',url,type(ex).__name__,flush=True);break
 save(OUT/'status.json',dict(stage='retrieving_static_inputs_not_running_experiments',downloaded=sum((CORPUS/Path(u).name).exists() for u in urls),errors=errors,model_calls=0,task_program_executions=0))
if errors:
 save(OUT/'status.json',dict(stage='blocked_static_input_retrieval',downloaded=sum((CORPUS/Path(u).name).exists() for u in urls),errors=errors,model_calls=0,task_program_executions=0));raise SystemExit(2)
for name in refs:
 b=(CORPUS/name).read_bytes();refs[name].update(sha256=sha(b),bytes=len(b))
records=[]
for suffix in ['bc286402395a','2098426a6055']:
 r=next(r for r in rows if r['run'].endswith(suffix));source=Path(sources[r['source_key']])/'verifier/file_structure.json';structure=read(source);root,mapping=next((root,m) for root,m in structure.items() if all(s in m for s in ['LLM','DNA','trapped_ion_and_qc','black_hole','music_history']))
 names=[n for values in mapping.values() for n in values];assert len(names)==103 and set(names)==set(refs)
 final=OUT/'local_final_layouts'/r['run'];final.mkdir(exist_ok=True,parents=True);files=[]
 for relative,names in mapping.items():
  assert not relative.startswith('/') and '..' not in Path(relative).parts
  for name in names:
   target=final/relative/name;target.parent.mkdir(exist_ok=True,parents=True)
   if not target.exists():os.link(CORPUS/name,target)
   assert sha(target.read_bytes())==refs[name]['sha256'];files.append(dict(relative_path=str(Path(relative)/name),**refs[name]))
 folder=E/'Ready-Without-New-Execution'/r['block']/r['run']/'saved_layout';folder.mkdir(exist_ok=True,parents=True);(folder/'original_file_structure.json').write_bytes(source.read_bytes());save(folder/'content_references.json',files)
 record=dict(run=r['run'],task=r['task'],block=r['block'],decision='no_new_execution_needed',provenance_kind='saved_original_layout_plus_retrieved_public_input_content',original_layout_sha256=sha(source.read_bytes()),original_root=root,local_final_layout=str(final),file_count=103,files=[dict(path=(folder/n).relative_to(E).as_posix(),sha256=sha((folder/n).read_bytes()),bytes=(folder/n).stat().st_size) for n in ['original_file_structure.json','content_references.json']],model_calls=0,task_program_executions=0,scoring_calls=0,classification_runs=0,original_score_not_replaced=True,limit='Original recorded subject placement preserved, not reclassified. Public input PDFs retrieved by the original versioned URLs; this is static reconstruction, not certification of old container byte identity. Full local trees exist; public input content is referenced by URL/hash instead of duplicating all papers in Git.')
 save(folder/'manifest.json',record);records.append(record)
out=dict(ready=2,records=records,model_calls=0,task_program_executions=0,scoring_calls=0,classification_runs=0);save(E/'static_organization_layouts_20261216.json',out);save(OUT/'status.json',dict(stage='ready',records=2,downloaded=100,classification_runs=0));(E/'offline_recovery/tools/restore_saved_organization_layouts_without_classification.py').write_bytes(Path(__file__).read_bytes());print('READY2 layouts; no classifier or agent executed',flush=True)
