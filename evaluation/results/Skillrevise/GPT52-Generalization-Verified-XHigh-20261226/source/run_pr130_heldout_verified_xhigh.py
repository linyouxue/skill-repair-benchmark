"""Rerun only the 18 PR130 held-out slots with the proven xhigh wire gate."""
import fcntl
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path.cwd().resolve()
sys.path.insert(0, str(ROOT))
from scripts import run_pr130_train_xhigh as strict
from scripts import repeat_generalization_gpt52 as prior

WORK = Path('/mnt/wsl/skillrevise-e-work')
OUT = WORK/'pr130-heldout-verified-xhigh'
SOURCE = prior.SOURCE
PREVIOUS = prior.OUTPUT/'prepared'
TASKS = {'flink-query': ('scale','stages','combined'),
         'reserves-at-risk-calc': ('group_01','group_02','group_03')}
REPEATS = ('repeat_01','repeat_02','repeat_03')
RAR_VERIFIER='bf__rar-verifier-calc25'
RAR_VERIFIER_ID='sha256:c032c8c92488ebc87dee3e14d1cb679b82a0195d7362cf5aaacf3502f298ba5f'
RAR_RECIPE_SHA256='a3537c87916b52d86e4fa1cdc8ad8b88dfedaadaabe9caae76f534bb7adb0a96'


def image_record(task, split):
    return strict.base.read(PREVIOUS/task/split/'images.json')['tasks'][task]


def image_id(host, tag):
    cmd=['docker','--host',host,'image','inspect','--format','{{.Id}}',tag]
    try: return subprocess.check_output(cmd,text=True,stderr=subprocess.DEVNULL).strip()
    except subprocess.CalledProcessError: return None


def ensure_images():
    # Stream only required immutable images; nothing is removed or created on D.
    source='unix:///var/run/docker.sock'
    dest=os.environ['DOCKER_HOST']
    missing=[]
    records=[]
    for task,splits in TASKS.items():
        for split in splits:
            record=image_record(task,split)
            tag,expected=record['image'],record['image_id']
            present=image_id(dest,tag)
            if present and present!=expected: raise RuntimeError('E image tag differs: '+tag)
            if not present:
                if image_id(source,tag)!=expected:
                    raise RuntimeError('Original image unavailable or differs: '+tag)
                missing.append(tag)
            records.append(record)
    if missing:
        print('Copying exact prebuilt images to E:',missing,flush=True)
        producer=subprocess.Popen(['docker','--host',source,'save',*missing],stdout=subprocess.PIPE)
        try:
            consumer=subprocess.run(['docker','--host',dest,'load'],stdin=producer.stdout,check=True)
        finally:
            producer.stdout.close()
            if producer.wait()!=0: raise RuntimeError('Source image export failed')
    for rec in records:
        assert image_id(dest,rec['image'])==rec['image_id'], rec['image']
    strict.base.write(OUT/'image_identity_receipt.json',records)
    print('All six E image IDs match original environments.',flush=True)


def prepare(task, split):
    source=SOURCE/task/split
    previous=PREVIOUS/task/split
    home=OUT/'prepared'/task/split
    expected=dict(strict.base.read(source/'prepared.json')['task_hashes'])
    transport=source/'download_transport_recovery.json'
    if transport.exists():
        for name,change in strict.base.read(transport)['changes'].items():
            relative='environment/'+name
            assert expected[relative]==change['original_sha256']
            expected[relative]=change['hardened_sha256']
    assert strict.base.hashes(previous/'tasks'/task)==expected, 'Previous task differs: '+task+'/'+split
    if not home.exists():
        home.mkdir(parents=True)
        shutil.copytree(previous/'tasks',home/'tasks')
        shutil.copy2(previous/'manifest.json',home/'manifest.json')
        shutil.copy2(previous/'images.json',home/'images.json')
    assert strict.base.hashes(home/'tasks'/task)==expected
    record=image_record(task,split)
    assert strict.base.read(home/'images.json')['tasks'][task]==record
    assert image_id(os.environ['DOCKER_HOST'],record['image'])==record['image_id']
    return home


def worker(task,split,repeat):
    assert task in TASKS and split in TASKS[task] and repeat in REPEATS
    if task=='reserves-at-risk-calc':
        install_cached_rar_verifier(split)
    strict.OUT=OUT
    strict.TASKS={task:split}
    strict.prepare=prepare
    strict.worker(task,repeat)


def install_cached_rar_verifier(split):
    """Reuse the identical verifier built for the three valid group_01 runs."""
    from benchflow.sandbox.docker import DockerSandbox
    import hashlib
    for group in TASKS['reserves-at-risk-calc']:
        recipe=PREVIOUS/'reserves-at-risk-calc'/group/'tasks/reserves-at-risk-calc/environment/Verifier.Dockerfile'
        assert hashlib.sha256(recipe.read_bytes()).hexdigest()==RAR_RECIPE_SHA256
    assert image_id(os.environ['DOCKER_HOST'],RAR_VERIFIER)==RAR_VERIFIER_ID
    assert len(list((OUT/'reserves-at-risk-calc/group_01').glob('repeat_*/evaluation.json')))==3
    override=OUT/'rar-verifier-cached.compose.yaml'
    body='services:\n  verifier:\n    image: '+RAR_VERIFIER+'\n    build: !reset null\n    pull_policy: never\n'
    if override.exists(): assert override.read_text()==body
    else: override.write_text(body)
    envdir=PREVIOUS/'reserves-at-risk-calc'/split/'tasks/reserves-at-risk-calc/environment'
    env=dict(os.environ,CONTEXT_DIR=str(envdir),HOST_ARTIFACTS_PATH=str(OUT/'compose-probe'))
    merged=json.loads(subprocess.check_output(['docker','compose','-f',str(envdir/'docker-compose.yaml'),
        '-f',str(override),'config','--no-consistency','--format','json'],env=env,text=True))['services']['verifier']
    assert not merged.get('build') and merged['image']==RAR_VERIFIER and merged['pull_policy']=='never'
    assert merged['network_mode']=='none', merged
    strict.base.write(OUT/'rar_verifier_cache_receipt.json',{
        'image':RAR_VERIFIER,'image_id':RAR_VERIFIER_ID,'recipe_sha256':RAR_RECIPE_SHA256,
        'source':'existing E daemon verifier from valid group_01 runs',
        'only_change':'runtime compose override disables rebuilding and pulling verifier',
        'task_files_and_scoring_unchanged':True})
    original=DockerSandbox._docker_compose_paths.fget
    def paths(self):
        existing=original(self)
        if self.environment_name!='reserves-at-risk-calc': return existing
        recipe=self.environment_dir/'Verifier.Dockerfile'
        assert hashlib.sha256(recipe.read_bytes()).hexdigest()==RAR_RECIPE_SHA256
        return [*existing,override]
    DockerSandbox._docker_compose_paths=property(paths)
    print('Using exact cached Reserves verifier',split,RAR_VERIFIER_ID,flush=True)


def archive_pre_prompt_timeout(dest):
    """Retry only a documented, unscored ACP failure before the first prompt."""
    if not dest.exists() or (dest/'evaluation.json').exists():
        return False
    results=list(dest.glob('jobs/*/*/benchmark_result.json'))
    if len(results)!=1:
        return False
    result=json.loads(results[0].read_text())
    error=str(result.get('error') or '')
    if result.get('execution_ok') is not False or result.get('reward') is not None:
        return False
    acp='ACP ' in error and 'timed out' in error and 'before the first prompt' in error
    verifier_pull=('Docker compose command failed for environment reserves-at-risk-calc' in error
                   and 'debian:trixie-slim' in error and 'registry-1.docker.io' in error
                   and 'EOF' in error and 'failed to resolve source metadata' in error)
    if not (acp or verifier_pull): return False
    if any(dest.glob('jobs/*/*/trajectory/llm_trajectory.jsonl')) or (dest/'upstream_effort.jsonl').exists():
        return False
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    archived=dest.with_name(dest.name+('.infra-acp-' if acp else '.infra-verifier-pull-')+stamp)
    strict.base.write(dest/'infrastructure_retry.json',{'reason':error,'reward':None,'pre_prompt':True,
        'archived_at':stamp,'replacement_handshake_timeout_sec':240,'score_based_retry':False,
        'recovery':'cached identical verifier' if verifier_pull else 'extended ACP handshake'})
    dest.rename(archived)
    print('ARCHIVED pre-prompt infrastructure failure:',archived,flush=True)
    return True


def main():
    if len(sys.argv)>1:
        return worker(*sys.argv[1:])
    OUT.mkdir(parents=True,exist_ok=True)
    with (OUT/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        prior.check_code()
        for task in TASKS:
            expected=strict.base.read(SOURCE/task/'freeze.json')['bundle_hashes']
            assert strict.base.hashes(SOURCE/task/'frozen_skills')==expected
        os.environ['BENCHFLOW_ACP_HANDSHAKE_TIMEOUT']='240'
        strict.base.write(OUT/'plan.json', {'source':str(SOURCE),'tasks':TASKS,'repeats':REPEATS,
            'reasoning_effort':'xhigh','training_rerun':False,'retry_on_score':False,'total':18,
            'acp_handshake_timeout_sec':240,'pre_prompt_infra_retry_limit':2})
        ensure_images()
        script=str(Path(__file__).resolve())
        progress=[]
        for task,splits in TASKS.items():
            for split in splits:
                for repeat in REPEATS:
                    dest=OUT/task/split/repeat
                    if not (dest/'evaluation.json').exists():
                        if dest.exists() and not archive_pre_prompt_timeout(dest):
                            raise RuntimeError('Unclassified incomplete attempt preserved: '+str(dest))
                        for attempt in range(3):
                            print('START',task,split,repeat,'attempt',attempt+1,flush=True)
                            completed=subprocess.run([sys.executable,script,task,split,repeat])
                            if completed.returncode==0 and (dest/'evaluation.json').exists(): break
                            if not archive_pre_prompt_timeout(dest) or attempt==2:
                                raise RuntimeError('No valid evaluation; inspect preserved evidence: '+str(dest))
                    else:
                        print('RETAIN',task,split,repeat,flush=True)
                    row=strict.base.read(dest/'evaluation.json')
                    progress.append({'task':task,'split':split,'repeat':repeat,'reward':row['result']['reward'],
                                     'response_effort_counts':row['response_effort_counts']})
                    strict.base.write(OUT/'progress.json',progress)
        print('DONE: all 18 held-out trials verified xhigh',flush=True)


if __name__=='__main__': main()
