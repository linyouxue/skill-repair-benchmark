"""Use canonical read-only validators, without modifying source artifacts."""
import collections,hashlib,importlib.util,json,sys
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments')
out=D/'results/Intermediate-Evidence-Supplement'
read=lambda p:json.loads(p.read_text())
root=Path('/home/eraser/skill-repair-benchmark/.agents/skills/benchflow-experiment-review/scripts')
def module(name):
 spec=importlib.util.spec_from_file_location(name,root/(name+'.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
v=module('validate_run_artifacts');s=module('extract_harness_skills')
sources=read(D/'.cache/delivery-review/sources.private.json')
doc=read(out/'delivery_index.json');rows=[]
for r in doc['runs']:
 if r['block']=='Archive':continue
 p=Path(sources[r['source_key']]);gate=v.validate_rollout(p)
 expected=[f.parent.name for f in (p/'inputs/skills').glob('*/SKILL.md')]
 llm=p/'trajectory/llm_trajectory.jsonl';context=s.infer_task_skill_context(llm,expected,None)
 checked=[str(llm)];events=s.read_jsonl(llm,limit=512)
 cat=s.extract_from_events(llm,events,checked,context)
 if cat is None:
  acp=s.sibling_acp_path(llm)
  if acp:
   checked.append(str(acp));cat=s.extract_from_events(acp,s.read_jsonl(acp,limit=512),checked,context)
 if cat is None:cat=s.unknown_result(llm,checked,context)
 folder=out/r['block']/r['condition']/r['run']
 report=dict(run=r['run'],validator_sha256=hashlib.sha256((root/'validate_run_artifacts.py').read_bytes()).hexdigest(),catalog_script_sha256=hashlib.sha256((root/'extract_harness_skills.py').read_bytes()).hexdigest(),artifact_gate=gate,catalog=cat,expected_task_skills=expected,scope='Current validator applied to historical evidence. Unhealthy historical runs retained as quarantined process evidence, never newly healthy training rows.')
 (folder/'trajectory_gate_and_catalog.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 r['artifact_audit']=(folder/'trajectory_gate_and_catalog.json').relative_to(out).as_posix()
 (folder/'record.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
 rows.append(dict(block=r['block'],run=r['run'],healthy=gate['healthy'],issues=gate['issues'],catalog_count=cat.get('skill_count'),task_skills_loading=cat.get('task_skills_loading'),manual_review_required=cat.get('manual_review_required'),expected=len(expected)))
 if len(rows)%25==0:print(len(rows),flush=True)
(out/'delivery_index.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n')
(out/'trajectory_audit_summary.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n')
print(collections.Counter((r['healthy'],r['task_skills_loading']) for r in rows),flush=True)
