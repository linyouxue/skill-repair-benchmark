"""Run two recovered stdlib parsers in network-off containers. No LLM calls."""
import ast,hashlib,json,shutil,subprocess,xml.etree.ElementTree as ET
from pathlib import Path
from benchflow._utils.task_authoring import task_digest
D=Path('/mnt/d/project/skillrevise-handoff-experiments');out=D/'results/Intermediate-Evidence-Supplement'
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
rows=read(out/'delivery_index.json')['runs']
routes=read(Path('runs/notification-completion-20261214/replay_routes.json'))
receipts=[]
for suffix in ['2736bdf3a873','19cfefb20053']:
 r=next(x for x in rows if x['run'].endswith(suffix))
 route=next(x['route'] for x in routes if x.get('run_id')==r['run'])
 task=Path(route['tasks_root'])/'dialogue-parser'
 cfg=read(out/r['run_configuration']);assert task_digest(task)==cfg['task_digest']
 image=route['image_id'];subprocess.run(['docker','image','inspect',image],check=True,stdout=subprocess.DEVNULL)
 f=next(f for f in read(out/r['editor_recovery']['index'])['files'] if f['original_path']=='/app/solution.py')
 source=out/f['output'];code=source.read_text();assert sha(source.read_bytes())==f['sha256']
 tree=ast.parse(code)
 for n in ast.walk(tree):
  if isinstance(n,ast.Import):assert all(a.name.split('.')[0] in {'json','re','collections','typing'} for a in n.names)
  if isinstance(n,ast.ImportFrom):assert n.module in {'json','re','collections','typing'}
 folder=out/r['block']/r['condition']/r['run']/'regenerated_control_example'
 receipt=folder/'receipt.json'
 if receipt.exists():receipts.append(read(receipt));continue
 folder.mkdir(parents=True,exist_ok=True)
 shutil.copyfile(source,folder/'solution.py');shutil.copyfile(task/'environment/script.txt',folder/'script.txt')
 deps=D/'.cache/dialogue-offline-pytest'
 cached=Path('/home/eraser/.cache/uv/archive-v0/2MTiPSNOpTUyQXXJ/lib/python3.12/site-packages')
 deps.mkdir(parents=True,exist_ok=True)
 for name in ['pytest','_pytest','pluggy','packaging','iniconfig','pygments','py.py','pytest-8.4.1.dist-info','pluggy-1.7.0.dist-info','packaging-26.4.dist-info','iniconfig-2.3.1.dist-info','pygments-2.21.0.dist-info']:
  source=cached/name;target=deps/name
  if not target.exists():
   if source.is_dir():shutil.copytree(source,target)
   else:shutil.copyfile(source,target)
 base=['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges','--memory','256m','--cpus','1','--pids-limit','64','--tmpfs','/tmp:rw,nosuid,nodev,size=16m','-v',str(folder)+':/app','-w','/app','--entrypoint','python']
 gen=subprocess.run(base+[image,'/app/solution.py'],capture_output=True,timeout=45)
 (folder/'program.log').write_bytes(gen.stdout+gen.stderr);assert gen.returncode==0
 json.loads((folder/'dialogue.json').read_text());assert (folder/'dialogue.dot').read_text().startswith('digraph')
 score=subprocess.run(base[:-2]+['-v',str(deps)+':/deps:ro','-v',str(task/'verifier')+':/verifier:ro','-e','PYTHONPATH=/deps','-e','PYTEST_DISABLE_PLUGIN_AUTOLOAD=1','--entrypoint','python',image,'-m','pytest','/verifier/test_outputs.py','--junitxml=/app/replay-junit.xml','-p','no:cacheprovider','-rA','-v'],capture_output=True,timeout=60)
 if (folder/'verifier.log').exists():
  n=len(list(folder.glob('verifier-attempt-*.log')))+1
  shutil.copyfile(folder/'verifier.log',folder/f'verifier-attempt-{n}.log')
 (folder/'verifier.log').write_bytes(score.stdout+score.stderr)
 assert score.returncode in (0,1)
 tests=list(ET.parse(folder/'replay-junit.xml').getroot().iter('testcase'))
 passed=sum(not any(n.tag in ['failure','error','skipped'] for n in t) for t in tests);assert tests
 data=dict(original_run=r['run'],kind='program_reexecution_not_original_export',original_reward=r['outcome']['reward'],new_partial_reward=round(passed/len(tests),3),passed=passed,total=len(tests),image_id=image,task_digest=cfg['task_digest'],network='none',pytest_runtime='current local site-packages, original task assertions unchanged',verifier_sha256=sha((task/'verifier/test_outputs.py').read_bytes()),files={p.name:sha(p.read_bytes()) for p in folder.iterdir() if p.is_file()},score_returncode=score.returncode,source_editor_state=f)
 receipt.write_text(json.dumps(data,indent=2)+'\n');receipts.append(data)
 print(r['run'],passed,len(tests),flush=True)
(out/'control_dialogue_reexecution.json').write_text(json.dumps(receipts,indent=2)+'\n')
