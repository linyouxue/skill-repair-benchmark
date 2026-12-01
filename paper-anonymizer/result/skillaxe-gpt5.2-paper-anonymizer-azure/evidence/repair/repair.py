import hashlib, json, os, runpy, sys, shutil
from pathlib import Path
root=Path.cwd()
dataset=root/'dataset/paper-anonymizer'
core=runpy.run_path(str(root.parent/'skillaxe-flink-gpt52-20261125/run_skillaxe_flink_generalization.py'))
model='gpt-5.2@AIHUBMIX-default'
source=dataset/'diagnosis'
stage=root/'training/input'
stage.mkdir(parents=True,exist_ok=False)
shutil.copytree(dataset/'environment/skills',stage/'skills')
shutil.copy2(source/'task_prompt.md',stage/'prompt.md')
(step:=stage/'hint.txt').write_text((source/'outputs/allowed_feedback.json').read_text()+'\nHistorical training trajectory (ATIF):\n'+(source/'records/atif.json').read_text())
request=stage/'request.json'
request.write_text(json.dumps(dict(trial_id='paper-anonymizer-train',prompt_file='prompt.md',hint_file='hint.txt',skills_dir='skills')))
key=core['read_env']()['WML_API_KEY']
assert key not in step.read_text(), 'diagnosis contains live credential'
os.environ['SKILLAXE_API_KEY']=key
adapter=root.parent.parent/'SkillAxe/work/controlled_skillaxe_gpt52_adapter.py'
method=runpy.run_path(str(adapter))
method['main'].__globals__['MODEL']=model
sys.argv=[str(adapter),str(request),str(root/'training/candidate')]
assert method['main']()==0
skills=root/'training/candidate/skills'
shutil.copytree(skills,root/'frozen-skills')
manifest={p.relative_to(skills).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(skills.rglob('*')) if p.is_file()}
(root/'frozen-skills.sha256.json').write_text(json.dumps(manifest,indent=2)+'\n')
