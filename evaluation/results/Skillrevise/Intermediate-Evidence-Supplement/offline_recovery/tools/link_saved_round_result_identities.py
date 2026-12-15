"""Resolve selected_run identities from saved result bytes, not folder-name guesses."""
import collections,csv,gzip,hashlib,io,json,re,tarfile
import publish_meeting_results as clean
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments');E=D/'results/Intermediate-Evidence-Supplement';REPO=D.parent/'skill-repair-benchmark-results'
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
rows=read(E/'round_crosswalk.json');formal=collections.defaultdict(list);archived=collections.defaultdict(list)
for r in read(E/'delivery_index.json')['runs']:
 if r['block']!='Archive':formal[r['run']].append(r)
 else:archived[r['run']].append(r)
for env in [D/'.env.unified.local',Path('/home/eraser/skillrevise-handoff-experiments/.env.unified.local')]:
 if env.exists():
  for line in env.read_text().splitlines():
   if '=' not in line or line.lstrip().startswith('#'):continue
   k,v=line.split('=',1);v=v.strip().strip('"\'')
   if re.search('KEY|TOKEN|SECRET|PASSWORD',k) and len(v)>12 and not v.startswith(('$','<')):clean.secrets.add(v)
changes=[];unresolved=[];cache={};positions=collections.Counter()
for row in rows:
 source=REPO/row['source']
 if str(source) not in cache:
  data=read(source);data=data if isinstance(data,list) else [data];flat=[]
  for task_ordinal,task in enumerate(data):
   for episode,ep in enumerate(task.get('episodes',[])):
    for it in ep.get('result',ep).get('iterations',[]):flat.append((task_ordinal,task,episode,ep,it))
  assert len(flat)==sum(x['source']==row['source'] for x in rows),'Source row count changed'
  cache[str(source)]=(sha(source.read_bytes()),flat)
 digest,flat=cache[str(source)];ordinal=positions[row['source']];positions[row['source']]+=1
 assert digest==row['source_sha256'],'Saved source bytes changed'
 task_ordinal,task,episode,ep,it=flat[ordinal]
 assert row['task']==task.get('task_id',ep.get('result',ep).get('task',{}).get('task_id'))
 assert row['episode']==episode and row['target']==ep.get('target_skill')
 assert row['iteration']==it.get('iteration_index') and row['diagnosis']==it.get('diagnosis')
 if row['run_id'] and row['run_id']!=row['task']:continue
 trace=it.get('evaluation',{}).get('with_skill',{});meta=trace.get('metadata',it.get('with_skill_metadata',{}))
 path=meta.get('published_benchmark_result')
 if not path or not Path(path).is_file():unresolved.append(dict(task=row['task'],reason='saved benchmark result absent',path=path));continue
 saved=read(Path(path));identifier=saved.get('rollout_id');task_id=saved.get('task_id');reward=saved.get('reward')
 if not identifier or task_id!=row['task']:
  unresolved.append(dict(task=row['task'],reason='saved task identity mismatch',path=path));continue
 score_aligned=row['original_score'] is None or reward==row['original_score']
 identity_only=Path(path).name=='run_selection.json' and reward is None
 if not score_aligned and not identity_only:
  unresolved.append(dict(task=row['task'],reason='saved reward differs; no automatic binding',path=path));continue
 proof=dict(path=path,source_sha256=sha(Path(path).read_bytes()),rollout_id=identifier,task_id=task_id,reward=reward,model=saved.get('model'),source_task_ordinal=task_ordinal,source_flat_iteration_ordinal=ordinal,source_kind=Path(path).name,score_aligned=score_aligned,basis='rollout_id read from explicitly referenced saved result/selection JSON; exact source hash, source order and task/episode/target/iteration/diagnosis projection validated; never inferred from folder name')
 if identity_only:
  proof['limit']='Identity binding only: saved selection reward is null while method metadata carries 0.0. Both are preserved; this does not certify a trustworthy original score. Both method batches reuse the same historical GPT-5.2 diagnosis input, not two independent runs.'
  folder=E/'saved_identity_originals';folder.mkdir(exist_ok=True);dest=folder/(proof['source_sha256'][:20]+'.json');dest.write_bytes(clean.clean(Path(path).read_bytes()));proof['saved_metadata_copy']=dest.relative_to(E).as_posix()
 row['run_id']=identifier;row['saved_result_identity']=proof
 row['evidence']=[f"{r['block']}/{r['condition']}/{r['run']}/record.json" for r in formal[identifier]]
 changes.append(dict(task=row['task'],episode=row['episode'],iteration=row['iteration'],source=row['source'],run_id=identifier,evidence=row['evidence'],proof=proof))
sources=read(D/'.cache/delivery-review/sources.private.json');archive_records={}
for row in rows:
 if row['evidence']:
  if row.get('evidence_kind')=='existing_archived_candidate':
   prior=read(E/row['evidence'][0])['existing_archive_record'];archive_records[prior['source_key']]=dict(run=prior['run'],record=row['evidence'][0],source_key=prior['source_key'])
  continue
 choices=[r for r in archived[row['run_id']] if r['task']==row['task'] and (row['original_score'] is None or r['outcome']['reward']==row['original_score'])]
 if len(choices)!=1:continue
 r=choices[0];key=r['source_key'];path=E/'archived_round_records'/(key[:20]+'.json');path.parent.mkdir(exist_ok=True)
 obj=dict(existing_archive_record=r,saved_configuration={},scope='Existing archived candidate execution, not a new trial or additional task; original outcomes preserved')
 root=Path(sources[key])
 for name in ['executor_request.json','benchmark_result.json','config.json','actual_image_identity.json']:
  p=root/name
  if p.is_file():
   raw=p.read_bytes();b=clean.clean(raw);obj['saved_configuration'][name]=dict(source_sha256=sha(raw),published_sha256=sha(b),content=json.loads(b))
 obj['saved_skill_files']=[dict(path=p.relative_to(root).as_posix(),sha256=sha(p.read_bytes()),bytes=p.stat().st_size) for p in sorted((root/'inputs/skills').rglob('*')) if p.is_file() and not p.is_symlink()]
 path.write_bytes(clean.clean((json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode()))
 row['evidence']=[path.relative_to(E).as_posix()];row['evidence_kind']='existing_archived_candidate'
 archive_records[key]=dict(run=r['run'],record=path.relative_to(E).as_posix(),source_key=key)
skill_files=0;skill_bytes=0
for key,record in archive_records.items():
 p=E/record['record'];obj=read(p);root=Path(sources[key]);target=E/'archived_round_inputs'/(key[:20]+'.tar.gz');target.parent.mkdir(exist_ok=True)
 manifest=[];buffer=io.BytesIO()
 with gzip.GzipFile(fileobj=buffer,mode='wb',mtime=0) as gz:
  with tarfile.open(fileobj=gz,mode='w') as out:
   for f in obj['saved_skill_files']:
    path=root/f['path'];assert path.is_file() and not path.is_symlink();raw=path.read_bytes();assert sha(raw)==f['sha256']
    b=clean.clean(raw);assert not re.search(rb'-----BEGIN (?:OPENSSH |RSA )?PRIVATE KEY',b)
    relative=path.relative_to(root/'inputs').as_posix();assert not relative.startswith('/') and '..' not in Path(relative).parts
    member=tarfile.TarInfo(relative);member.size=len(b);member.mode=path.stat().st_mode&0o777;out.addfile(member,io.BytesIO(b))
    manifest.append(dict(member=relative,source_sha256=f['sha256'],published_sha256=sha(b),bytes=len(b),redacted=raw!=b));skill_files+=1;skill_bytes+=len(b)
 b=buffer.getvalue()
 if not target.exists() or target.read_bytes()!=b:target.write_bytes(b)
 obj['saved_skill_package']=dict(path=target.relative_to(E).as_posix(),sha256=sha(b),members=manifest,scope='Complete saved inputs/skills for this historical archived execution, credential-sanitized with per-file original/published hashes; inventory alone is not proof of native model use')
 p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
all_bindings=[dict(task=r['task'],episode=r['episode'],iteration=r['iteration'],source=r['source'],run_id=r['run_id'],evidence=r['evidence'],proof=r['saved_result_identity']) for r in rows if r.get('saved_result_identity')]
remaining=[dict(task=r['task'],run_id=r['run_id'],source=r['source'],reason='No uniquely identified formal or archive execution record; generic identifier is not certified as an execution ID') for r in rows if not r['evidence']]
summary=dict(date='2026-12-16',rows=len(rows),newly_resolved_this_pass=len(changes),recovered_from_saved_results=len(all_bindings),rows_with_saved_run_id=sum(bool(r['run_id']) for r in rows),linked_rows=sum(bool(r['evidence']) for r in rows),score_alignment_warnings=[b for b in all_bindings if b['proof'].get('score_aligned') is False],unique_additional_archive_records=len(archive_records),complete_saved_skill_packages=len(archive_records),saved_skill_files=skill_files,saved_skill_bytes=skill_bytes,archive_records=list(archive_records.values()),unresolved=unresolved,unbound_rows=remaining,bindings=all_bindings,model_calls=0,program_executions=0,scoring_calls=0)
def save(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
save(E/'round_crosswalk.json',rows);save(E/'saved_round_identity_recovery_20261216.json',summary)
f=io.StringIO();keys=['source','task','episode','target','iteration','run_id','linked_records','has_diagnosis','has_proposal','decision'];w=csv.DictWriter(f,keys);w.writeheader()
for r in rows:w.writerow({**{k:r[k] for k in keys if k in r},'linked_records':len(r['evidence']),'has_diagnosis':bool(r['diagnosis']),'has_proposal':bool(r['proposed_revision']),'decision':r['decision']['decision']})
(E/'round_crosswalk.csv').write_text(f.getvalue(),encoding='utf-8-sig')
(E/'offline_recovery/tools/link_saved_round_result_identities.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps({k:v for k,v in summary.items() if k not in ['bindings','unresolved','archive_records','unbound_rows','score_alignment_warnings']}));print('unresolved generic execution bindings',len(remaining),'score-field warnings',len(summary['score_alignment_warnings']))
