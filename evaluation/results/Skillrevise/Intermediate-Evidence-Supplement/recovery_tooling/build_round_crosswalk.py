"""Link evaluated versions to run evidence; proposals are never same-round executions."""
import collections,csv,hashlib,io,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
repo=ROOT.parent/'skill-repair-benchmark-results'
D=ROOT/'results/Intermediate-Evidence-Supplement'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
doc=read(D/'delivery_index.json')
lookup=collections.defaultdict(list)
for r in doc['runs']:
 if r['block']!='Archive':lookup[r['run']].append(f"{r['block']}/{r['condition']}/{r['run']}/record.json")
rows=[]
base=repo/'evaluation/results/Skillrevise'
main=base/'RevisionStageAudit-Fail39-v1/crosswalk/decision_crosswalk.json'
for source in [main,*sorted((base/'Intermediate-Evidence-20261214/derived').rglob('selection.json'))]:
 data=read(source);data=data if isinstance(data,list) else [data]
 for task in data:
  for ordinal,e in enumerate(task.get('episodes',[])):
   result=e.get('result',e)
   for it in result.get('iterations',[]):
    evaluation=it.get('evaluation',{});trace=evaluation.get('with_skill',{})
    meta=trace.get('metadata',it.get('with_skill_metadata',{}))
    bm=meta.get('benchmark_result',{})
    run=trace.get('run_id') or bm.get('rollout_id')
    if not run:
     path=meta.get('published_benchmark_result')
     # Do not guess an old public run ID merely from a selected_run folder.
     if path and Path(path).parent.name!='selected_run':run=Path(path).parent.name
    row=dict(source=source.relative_to(repo).as_posix(),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),task=task.get('task_id',result.get('task',{}).get('task_id')),episode=ordinal,target=e.get('target_skill'),iteration=it.get('iteration_index'),evaluated_skill=it.get('skill',{'skill_id':it.get('skill_id'),'skill_version':it.get('skill_version')}),run_id=run,evidence=lookup.get(run,[]),diagnosis=it.get('diagnosis'),proposed_revision=it.get('revision'),utility=evaluation.get('utility',it.get('utility')),original_score=meta.get('reward'),decision={k:e.get(k) for k in ['accepted','accepted_revision','decision','score_before','score_after']},mapping='evaluation belongs to evaluated_skill; proposed_revision is a separate next candidate, NOT evidence this revision ran')
    rows.append(row)
(D/'round_crosswalk.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
f=io.StringIO();keys=['source','task','episode','target','iteration','run_id','linked_records','has_diagnosis','has_proposal','decision']
w=csv.DictWriter(f,keys);w.writeheader()
for r in rows:w.writerow({**{k:r[k] for k in keys if k in r},'linked_records':len(r['evidence']),'has_diagnosis':bool(r['diagnosis']),'has_proposal':bool(r['proposed_revision']),'decision':r['decision']['decision']})
(D/'round_crosswalk.csv').write_text(f.getvalue(),encoding='utf-8-sig')
print('rounds',len(rows),'exact IDs',sum(bool(r['run_id']) for r in rows),'linked',sum(bool(r['evidence']) for r in rows))
