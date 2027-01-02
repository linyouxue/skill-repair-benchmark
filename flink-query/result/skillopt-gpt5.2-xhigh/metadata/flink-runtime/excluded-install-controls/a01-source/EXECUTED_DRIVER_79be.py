"""Flink AMD64 install-only CANDIDATE; no actual execution authorized by source.

Default dry only. Reuses genuine native prebuilt image and unchanged constrained
installer. No Rollout.install_agent/connect/prompt/run/verify or provider config.
"""
import argparse,asyncio,importlib.util,hashlib,json,os
from datetime import datetime,timezone
from pathlib import Path
import shlex,shutil,sys,time,uuid
ROOT=Path(__file__).resolve().parents[4];HERE=Path(__file__).resolve().parent
BATCH=ROOT/'experiments/gpt52-generalization-xhigh-20261219'
MANIFEST=ROOT/'experiments/stable-runtime-20261219/frozen-agent-install/R1_CONSTRAINTS_CANDIDATE.json'
HELPER=ROOT/'scripts/gpt52_frozen_agent_install.py'
OLD=ROOT/'experiments/stable-runtime-20261219/frozen-agent-install/run_install_canary.py'
PROBE=HERE/'entrypoint_import_probe.py';CANARY=BATCH/'RUNTIME_CANARY_flink-query.json'
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
load=lambda p:json.loads(Path(p).read_bytes())
def write(p,value):
 p.parent.mkdir(parents=True,exist_ok=True);fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'w') as f:json.dump(value,f,indent=2);f.write('\n')
def inspect():
 assert sha(HELPER)=='790e33e113c57e5cfd11f324116af1f1eb202fb0a3551d18170bba3619c35023'
 assert sha(MANIFEST)=='94e77ea2451b915bc2d95ca215b197d300e3082df55f3f79330175008bfde74e'
 assert sha(BATCH/'plan.json')=='c1418f9aabb6e97205a4bf16f813f215161633aa4dfd5f3b04dd848a44f90640'
 sys.path.insert(0,str(ROOT));from scripts.gpt52_frozen_agent_install import FrozenAgentInstall
 freeze=FrozenAgentInstall(MANIFEST);plan=load(BATCH/'plan.json');slot=next(s for s in plan['tasks']['flink-query']['slots'] if s['split']=='scale' and s['trial']==1)
 for rel,h in slot['prepared_sha256'].items():assert sha(Path(slot['task_path'])/rel)==h
 assert len(slot['prepared_sha256'])==45 and len(slot['core_sha256'])==13
 assert {p.relative_to(Path(slot['task_path'])).as_posix() for p in Path(slot['task_path']).rglob('*') if p.is_file()}==set(slot['prepared_sha256'])
 return freeze,slot

def image_source(approval):
 c=load(CANARY);directory=Path(c['directory']);reportfile=directory/'REPORT.json'
 assert c['task']=='flink-query' and c['passed'] is True and c['model_calls']==0
 assert directory.resolve().is_relative_to((BATCH/'runtime_canaries/flink-query').resolve()) and not directory.is_symlink()
 assert sha(CANARY)==approval['canonical_Flink_canary_sha256'] and sha(reportfile)==c['report_sha256']==approval['native_Flink_REPORT_sha256']
 report=load(reportfile);assert report['passed'] is True and report['execution_helper_sha256']=='f30d7fe8a2278d1028962fb12404d9dc06fdbb894c869542d5969b220074061d'
 assert report['controller_sha256']=='185cfeab833cf88bef283e892445d90df9ca68ce8b6d05285ce6cc0a22b4050f'
 assert report['image']['architecture']=='amd64' and report['image']['os']=='linux'
 assert report['image']['id']==approval['expected_image_id'] and approval['native_canary_result_independently_reviewed'] is True
 return report

def protected(slot):
 paths=[Path(__file__),PROBE,HELPER,MANIFEST,OLD,BATCH/'plan.json',CANARY,ROOT/'scripts/run_generalization_xhigh.py',ROOT/'scripts/generalization_resources.py',ROOT/'scripts/certify_flink_native_canary.py']
 paths += [Path(slot['task_path'])/rel for rel in slot['prepared_sha256']]
 paths += [p for p in (BATCH/'frozen/flink-query').rglob('*') if p.is_file()]
 return {str(p.relative_to(ROOT)):sha(p) for p in paths}

async def execute(approvalfile,output):
 os.umask(0o077)
 assert approvalfile.absolute()==BATCH/'startup_checks/ROOT_FLINK_AMD64_INSTALL_APPROVAL.json' and not approvalfile.is_symlink()
 approval=load(approvalfile)
 assert approval['root_install_only_approved'] is approval['independent_code_review_complete'] is approval['reserves_delivery_closed'] is approval['network_capacity_control_passed'] is True
 assert approval['model_calls_approved']==0 and approval['driver_sha256']==sha(Path(__file__)) and approval['probe_sha256']==sha(PROBE)
 reviewfile=Path(approval['independent_code_review_file']);assert reviewfile.resolve().is_relative_to(HERE.resolve()) and sha(reviewfile)==approval['independent_code_review_sha256']
 review=load(reviewfile);assert review['code_ready'] is True and review['review_complete'] is True and review['blocking_findings']==[] and review['reviewed_driver_sha256']==sha(Path(__file__))
 assert approval['output']==str(output) and output.parent==BATCH/'install_canaries/flink-query' and not output.exists() and not output.is_symlink()
 for node in (output,*output.parents):
  if node==ROOT.parent:break
  assert not node.is_symlink()
 assert os.environ.get('PYTHON_DOTENV_DISABLED')=='1'
 assert not any(os.environ.get(k) for k in ('LLM_API_KEY','OPENAI_API_KEY','ANTHROPIC_API_KEY','AI360_API_KEY','BENCHFLOW_PROVIDER_API_KEY')), 'Use isolated no-key env; never log key values'
 freeze,slot=inspect();source=image_source(approval);before=protected(slot);output.mkdir(parents=True,mode=0o700)
 os.environ['DOCKER_DEFAULT_PLATFORM']='linux/amd64';os.environ['DOCKER_API_VERSION']='1.52';os.environ['LITELLM_LOCAL_MODEL_COST_MAP']='True'
 label='flink-x86-install-'+uuid.uuid4().hex[:12];task=output/'tasks/flink-query';shutil.copytree(slot['task_path'],task)
 compose=task/'environment/docker-compose.yaml';text=compose.read_text();assert text.count(slot['label'])==1;compose.write_text(text.replace(slot['label'],label))
 import yaml
 taskfile=task/'task.md';parts=taskfile.read_text().split('---',2);cfg=yaml.safe_load(parts[1]);original_cfg=json.loads(json.dumps(cfg));cfg['environment']['docker_image']=source['image']['id'];taskfile.write_text(parts[0]+'---\n'+yaml.safe_dump(cfg,sort_keys=False)+'---'+parts[2])
 roundtrip=yaml.safe_load(taskfile.read_text().split('---',2)[1]);del roundtrip['environment']['docker_image'];assert roundtrip==original_cfg and taskfile.read_text().split('---',2)[2]==parts[2]
 hashes=dict(slot['prepared_sha256']);hashes.update({'task.md':sha(taskfile),'environment/docker-compose.yaml':sha(compose)})
 write(output/'CONTROL_COPY_PROVENANCE.json',{'original_prepared_sha256':slot['prepared_sha256'],'control_prepared_sha256':hashes,'only_changed_files':['task.md','environment/docker-compose.yaml'],'task_metadata_only_new_key':'environment.docker_image','prebuilt_image_id':source['image']['id'],'task_body_unchanged':True})
 sys.path.insert(0,str(ROOT/'skill-repair-benchmark/src'))
 from benchflow.rollout import Rollout,RolloutConfig
 from benchflow.contracts import default_rollout_planes
 from benchflow import rollout_planes
 from benchflow.agents import registry
 from scripts.generalization_resources import ResourceRecorder,command,resource_gates_passed
 from scripts.run_generalization_xhigh import EvidencePlanes
 from scripts.gpt52_frozen_agent_install import normalized_versions
 from scripts.certify_flink_native_canary import resource_records
 assert sha(ROOT/'scripts/certify_flink_native_canary.py')=='baa7124d165f0ec88a11297d413aa3248b2bf7bb3b19499e69d1f07299118cbf'
 assert not command(['docker','ps','-q']).split()
 oldspec=importlib.util.spec_from_file_location('prior_install_capture',OLD);old=importlib.util.module_from_spec(oldspec);oldspec.loader.exec_module(old)
 assert sha(OLD)=='defb1adcd44158bd6f9623d4be69c16baec2c20c3a37242cd0f371f9909ffe19'
 recorder=ResourceRecorder(output,label,workspace='/app/workspace');planes=EvidencePlanes(default_rollout_planes(),'flink-query',output,recorder)
 config=RolloutConfig.from_legacy(task_path=task,agent='oracle',model=None,environment='docker',sandbox_user='agent',skill_mode='no-skill',usage_tracking='off',force_build=False,job_name='flink-x86-install-only',rollout_name=label,jobs_dir=output/'environment-jobs');config.planes=planes;rollout=Rollout(config)
 report={'schema':'Flink-amd64-exact171-install-only-v1','model_calls':0,'connect_prompt_grade_or_oracle_execution':False,'source_native_canary_image':source['image'],'source_native_canary_container_id':source['container_id'],'protected_sha256_before':before,'passed':False};primary=None;old_config=registry.AGENTS['openhands'];old_launch=registry.AGENT_LAUNCH['openhands'];recorder.start()
 try:
  await rollout.setup();await rollout.start();capture=old.CaptureExec(rollout._env,output/'exec-logs')
  sample=await asyncio.to_thread(recorder.sample);running=[c for c in sample['containers'] if c['state']['Running']];assert sample['probe_complete'] is True and len(running)==1
  cid=running[0]['id'];assert cid!=source['container_id'] and running[0]['memory_limit']==4294967296 and running[0]['nano_cpus']==4000000000;report['container_id']=cid
  actual_image=json.loads(command(['docker','inspect','--format','{{json .Image}}',cid]));assert actual_image==source['image']['id'];report['actual_image_id']=actual_image
  toolchain=await capture.exec('set -eu; uname -m; python3 --version; java -version; flink --version',user='root',timeout_sec=180);assert toolchain.return_code==0 and 'x86_64' in toolchain.stdout and '1.20.3' in toolchain.stdout and '17.' in toolchain.stdout+(toolchain.stderr or '')
  expected_workspace={'/app/workspace/'+p.removeprefix('environment/workspace/'):h for p,h in slot['core_sha256'].items() if p.startswith('environment/workspace/')}
  hashcode="import json,hashlib;from pathlib import Path; paths="+repr(list(expected_workspace))+";print(json.dumps({p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in paths}))"
  initial=await capture.exec('python3 -c '+shlex.quote(hashcode),user='root',timeout_sec=90);assert initial.return_code==0 and json.loads(initial.stdout)==expected_workspace
  await rollout_planes.setup_sandbox_user(capture,'agent',workspace='/app/workspace',timeout_sec=120)
  freeze.install();installed=await rollout_planes.install_agent(capture,'openhands',output/'install-only-rollout',sandbox_setup_timeout=120)
  frozen=load(output/'install-only-rollout/agent/FROZEN_AGENT_INSTALL.json');assert frozen['passed'] is True and frozen['machine']=='x86_64' and frozen['platform']=='linux' and frozen['actual_versions']==freeze.expected and frozen['actual_packages']==171
  assert installed.launch_cmd==old_launch and installed.install_timeout==old_config.install_timeout
  uv=await capture.exec('set -eu; export PATH="/root/.local/bin:$PATH"; uv --version; uv tool install --help',user='root',timeout_sec=30);assert uv.return_code==0 and '--constraints' in uv.stdout
  remote='/tmp/skillopt-flink-amd64-import-probe.py';await capture.upload_file(PROBE,remote)
  imports={}
  for user in ('root','agent'):
   result=await capture.exec('/root/.local/share/uv/tools/openhands/bin/python -I '+shlex.quote(remote)+' --approved-in-container-only',user=user,timeout_sec=90)
   write(output/('IMPORT_'+user+'.json'),{'user':user,'return_code':result.return_code,'stdout_is_none':result.stdout is None,'stderr_is_none':result.stderr is None,'stdout_sha256':hashlib.sha256((result.stdout or '').encode()).hexdigest(),'stderr_sha256':hashlib.sha256((result.stderr or '').encode()).hexdigest()});assert result.return_code==0 and isinstance(result.stdout,str) and bool(result.stdout.strip()), 'Import probe must return nonempty JSON stdout'
   value=json.loads(result.stdout);assert value['passed'] is True and value['machine']=='x86_64' and value['python'][:2]==[3,12] and normalized_versions(value['distributions'])==freeze.expected and value['network_attempts']==value['subprocess_attempts']==0;imports[user]=value
  final_workspace=await capture.exec('python3 -c '+shlex.quote(hashcode),user='root',timeout_sec=90);assert final_workspace.return_code==0 and json.loads(final_workspace.stdout)==expected_workspace
  report.update(exact171_installed=True,root_and_agent_entrypoint_imports=imports,uv_version_and_help_checked=True,native_install_timeout_and_launch_unchanged=True,frozen_install_report_sha256=sha(output/'install-only-rollout/agent/FROZEN_AGENT_INSTALL.json'))
 except BaseException as exc:primary=exc;report['error_type']=type(exc).__name__
 finally:
  errors=[]
  try:freeze.uninstall();report['native_aliases_restored']=registry.AGENTS['openhands'] is old_config and registry.AGENT_LAUNCH['openhands']==old_launch
  except BaseException as exc:errors.append(type(exc).__name__)
  try:await rollout.cleanup();report['cleanup_passed']=True
  except BaseException as exc:errors.append(type(exc).__name__)
  try:recorder.stop()
  except BaseException as exc:errors.append(type(exc).__name__)
  try:
   resources=load(output/'resource_summary.json');stopped=load(output/'RESOURCE_STOP.json')
   assert stopped['background_thread_stopped_before_container_stop'] is True and stopped['final_live_probe_complete'] is True and stopped['final_live_containers']==1
   report['resource_raw_gate']=resource_records(output,report,resources,stopped);report['resources']=resources;report['resource_stop']=stopped;assert resource_gates_passed(resources)
   report['retained_container']=json.loads(command(['docker','inspect','--format','{"id":{{json .Id}},"image":{{json .Image}},"state":{{json .State}}}',report['container_id']]))
   assert report['retained_container']['state']['Status']=='exited' and report['retained_container']['image']==source['image']['id']
   report['protected_unchanged']=all(sha(ROOT/p)==h for p,h in before.items());assert report['protected_unchanged']
   assert all(sha(task/p)==h for p,h in hashes.items())
  except BaseException as exc:errors.append(type(exc).__name__)
  report.update(cleanup_errors=errors,passed=primary is None and not errors and report.get('exact171_installed',False) and report.get('native_aliases_restored',False),formal_execution_approved=False,finished_at=datetime.now(timezone.utc).isoformat())
  write(output/'REPORT.json',report);write(output/'ARTIFACT_MANIFEST.json',{p.relative_to(output).as_posix():sha(p) for p in output.rglob('*') if p.is_file() and p.name!='ARTIFACT_MANIFEST.json'})
 if not report['passed']:raise RuntimeError('Install-only proof failed; preserve originals, never relax versions/start model')
 print(json.dumps({'passed':True,'model_calls':0,'formal_execution_approved':False,'report_sha256':sha(output/'REPORT.json')}))

def main():
 p=argparse.ArgumentParser();p.add_argument('--execute-approved',action='store_true');p.add_argument('--approval',type=Path);p.add_argument('--output',type=Path);a=p.parse_args()
 if not a.execute_approved:
  freeze,slot=inspect();print(json.dumps({'dry_run':True,'Docker_calls':0,'writes':0,'expected_packages':len(freeze.expected),'prepared_files':len(slot['prepared_sha256']),'core_files':len(slot['core_sha256']),'actual_image_id_bound':False}));return
 assert a.approval is not None and a.output is not None;asyncio.run(execute(a.approval,a.output.absolute()))
if __name__=='__main__':main()
