
import hashlib,json,os,runpy,shutil,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parent
cloud=root.parent.parent
runtime=runpy.run_path(str(root.parent/'skillaxe-flink-gpt52-20261125/run_skillaxe_flink_generalization.py'))
configs=list((cloud/'private').glob('skilltta-flink-azure.*.env'))
assert len(configs)==1
runtime['read_env'].__globals__['ENV_FILE']=configs[0]
def hashes(folder):
    return {p.relative_to(folder).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.rglob('*')) if p.is_file()}
(root/'repair-input-sha256.json').write_text(json.dumps(hashes(root/'repair-input'),indent=2))
env=dict(os.environ,SKILLAXE_API_KEY=runtime['read_env']()['WML_API_KEY'])
adapter=cloud/'SkillAxe/work/controlled_skillaxe_gpt52_adapter.py'
subprocess.run([sys.executable,str(adapter),str(root/'repair-input/request.json'),str(root/'candidate')],env=env,check=True)
response=json.loads((root/'candidate/response.json').read_text())
assert response['repair_model']=='gpt-5.2@AZUREOPENAI-default'
frozen=root/'frozen-skills'
shutil.copytree(root/'candidate/skills',frozen)
(root/'frozen-skills.sha256.json').write_text(json.dumps(hashes(frozen),indent=2))
for path in sorted(frozen.rglob('*'),reverse=True):
    path.chmod(0o555 if path.is_dir() else 0o444)
frozen.chmod(0o555)
