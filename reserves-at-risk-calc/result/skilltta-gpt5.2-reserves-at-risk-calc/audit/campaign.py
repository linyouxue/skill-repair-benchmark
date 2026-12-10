import collections
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from audited_adapter import BASE_URL, MODEL, file_map, sha256, write_json
from run_skilltta_controlled import read_env

root = Path(__file__).resolve().parents[1]
cloud = root.parent.parent
audit = root / 'audit'
training = root / 'training'
source = root / 'source/reserves-at-risk-calc'
docker = ['sudo', '-n', 'docker']
splits = ('train', 'group_01', 'group_02', 'group_03')
model = 'vllm/' + MODEL

def load(path):
    return json.loads(path.read_text())

def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

def store(path, value):
    tmp = path.with_suffix('.tmp')
    write_json(tmp, value)
    tmp.replace(path)

def task_for(split):
    return root / 'exports' / split / 'tasks/reserves-at-risk-calc'

def verify_exports():
    for split in splits:
        acceptance = audit / 'environment' / split
        assert file_map(task_for(split)) == load(acceptance/'export-hashes.json')
        evidence = load(acceptance/'acceptance.json')
        assert evidence['verifier_exit'] == 0 and sha256(acceptance/'verifier.log') == evidence['verifier_log_sha256']
        assert file_map(acceptance/'reference') == evidence['score_sha256']
        assert load(acceptance/'reference/accuracy.json')['correct_items'] == 43

def review(run, split, evidence, images, bundle):
    task = task_for(split)
    result = load(run/'benchmark_result.json')
    raw = load(run/'result.json')
    request = load(run/'executor_request.json')
    assert all(result.get(key) is True for key in ('execution_ok','trajectory_complete',
        'iteration_accounting_complete','skill_exposure_verified','protocol_evidence_valid')), 'Executor evidence incomplete'
    assert not any(result.get(key) for key in ('error','export_error','verifier_error')), 'Executor error'
    assert result['model'] == model and result['provider_base_url'] == BASE_URL and result['reasoning_effort'] == 'xhigh'
    assert load(run/'config.json')['agent'] == 'openhands'
    assert request['condition'] == 'method-skill' and raw['executor']['max_parent_iterations_per_step'] == 60
    assert request['completion_guard']['text_only_retry_limit_per_step'] == 3
    assert file_map(run/'inputs/skills') == file_map(bundle)
    actual = load(evidence/'actual-images.json')
    assert {k:v['id'] for k,v in actual.items()} == {k:v['id'] for k,v in images.items()}
    acp, llm = (rows(run/'trajectory'/f'{part}_trajectory.jsonl') for part in ('acp','llm'))
    assert acp and llm and acp[-1]['type'] == 'agent_iteration_outcome'
    calls = {e['tool_call_id']:e for e in acp if e.get('tool_call_id')}
    assert all(e.get('status') in ('completed','failed','cancelled','canceled') for e in calls.values()), 'Unclosed tool call'
    started, received = (rows(evidence/f'wire{suffix}.jsonl') for suffix in ('.started',''))
    key = lambda row: (row['timestamp'],row['body_sha256'])
    assert received and collections.Counter(map(key,started)) == collections.Counter(map(key,received)), 'Incomplete wire audit'
    recovered, successes = [], {}
    for index, event in reversed(list(enumerate(received, 1))):
        assert (event['model'],event['reasoning_effort'],event['endpoint']) == (MODEL,'xhigh',BASE_URL+'/chat/completions')
        digest = event['body_sha256']
        if event.get('status_code') == 200:
            successes[digest] = index
        else:
            assert digest in successes, f'Unrecovered provider exchange {index}'
            recovered.append({'failed':index,'recovered':successes[digest],'request_sha256':digest})
    book = run/'artifacts/task-output/rar_result.xlsx'
    assert book.is_file() and book.stat().st_size, 'Required output workbook missing'
    import openpyxl
    wb = openpyxl.load_workbook(book,read_only=True)
    try:
        assert 'Answer' in wb.sheetnames, 'Answer worksheet missing'
        sheets = wb.sheetnames
    finally:
        wb.close()
    score = load(run/'verifier/accuracy.json')
    assert score['input_status'] == 'ok', score['input_status']
    assert score['total_items'] == 43 and len(score['item_feedback']) == 43
    correct = sum(item['correct'] for item in score['item_feedback'])
    assert correct == score['correct_items']
    assert score['accuracy'] == correct/43 == result['reward'] == float((run/'verifier/reward.txt').read_text())
    tests = load(run/'verifier/ctrf.json')['results']
    assert len(tests['tests']) == 43 and tests['summary']['passed'] == correct
    replay = evidence/'replay'
    replay.mkdir()
    log = evidence/'verifier-replay.log'
    command = docker + ['run','--rm','--network','none',
        '-v',f'{book}:/root/output/rar_result.xlsx:ro','-v',f'{task/"verifier"}:/verifier:ro',
        '-v',f'{replay}:/logs/verifier',images['verifier']['id'],'bash','/verifier/test.sh']
    with log.open('x') as stream:
        exit_code = subprocess.run(command,stdout=stream,stderr=subprocess.STDOUT).returncode
    store(evidence/'verifier-replay.json',{'command':command,'exit_code':exit_code,'log_sha256':sha256(log)})
    assert exit_code == 0 and load(replay/'accuracy.json') == score, 'Verifier replay disagrees'
    return {'correct':correct,'total':43,'reward':result['reward'],'verifier_exit':exit_code,
            'workbook':str(book.relative_to(root)),'workbook_sha256':sha256(book),'worksheets':sheets,
            'model':model,'endpoint':BASE_URL,'effort':'xhigh','images':actual,'recovered_requests':recovered,
            'llm_requests':len(llm),'wire_requests':len(received),'termination':acp[-1],
            'last_tool_events':[{'event':i,'title':e.get('title'),'status':e.get('status')}
                for i,e in list(enumerate(acp,1))[-12:] if e.get('type')=='tool_call'],
            'incorrect_items':[item for item in score['item_feedback'] if not item['correct']]}

def run_attempt(slot, split, bundle, number, previous):
    name = f'skilltta-rar-{slot}-a{number:02d}'
    evidence = audit/'attempts'/name
    jobs = root/'rollouts'/split/'jobs'
    run = jobs/'skilltta'/name
    if (evidence/'review.json').is_file():
        return load(evidence/'review.json')
    evidence.mkdir(parents=True,exist_ok=False)
    images_path = audit/'environment'/split/'images.json'
    images = load(images_path)['images']
    overlay = evidence/'compose.yaml'
    overlay.write_text(f"""services:
  main:
    image: {images['main']['tag']}
    pull_policy: never
    build: !reset null
    volumes:
      - {bundle}:/skills:ro
  verifier:
    image: {images['verifier']['tag']}
    pull_policy: never
    build: !reset null
""")
    token = read_env(Path(os.environ['WML_GPT52_ENV_FILE']))['WML_API_KEY']
    env = dict(os.environ,BENCHFLOW_PROVIDER_API_KEY=token,OPENAI_API_KEY=token,
        BENCHFLOW_PROVIDER_BASE_URL=BASE_URL,BENCHMARK_MODEL=model,BENCHMARK_REASONING_PROFILE='xhigh',
        SKILLTTA_REASONING_EFFORT='xhigh',SKILLTTA_WIRE_AUDIT=str(evidence/'wire.jsonl'),
        PYTHONPATH=str(root.parent/'skilltta-paper-gpt52-aihubmix/runtime'),
        PAPER_IMAGE_MANIFEST=str(images_path),PAPER_COMPOSE_OVERRIDE=str(overlay),
        PAPER_ATTEMPT_IMAGES=str(evidence/'actual-images.json'),
        GIT_CONFIG_COUNT='1',GIT_CONFIG_KEY_0='url.git://host.docker.internal:9418/extensions-git.insteadOf',
        GIT_CONFIG_VALUE_0='https://github.com/OpenHands/extensions')
    env['PATH']=f"{root/'pinned-bin'}:{cloud/'WML/method/runtime-bin'}:{env['PATH']}"
    command=[str(cloud/'shared/.venv/bin/python'),str(root/'method_source/run_rar_rollout.py'),
             '--split',split,'--rollout-id',name,'--tasks-root',str(task_for(split).parent),
             '--jobs-root',str(jobs),'--skill-bundle',str(bundle)]
    print('Starting',name,flush=True)
    with (evidence/'run.log').open('x') as log:
        code=subprocess.run(command,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
    record={'attempt':name,'previous_attempt':previous,'configuration_differences':[],
            'run':str(run.relative_to(root)),'launch_exit':code,'run_log_sha256':sha256(evidence/'run.log'),
            'bundle_hashes':file_map(bundle),'issues':[]}
    if code:
        record['issues'].append(f'Launcher exit {code}')
    try:
        record.update(review(run,split,evidence,images,bundle))
    except Exception as error:
        record['issues'].append(f'{type(error).__name__}: {error}')
    store(evidence/'review.json',record)
    print(name,record.get('reward'),record['issues'],flush=True)
    return record

def main():
    verify_exports()
    adapter_name=os.environ.get('RAR_ADAPTER_ATTEMPT','adapter-a18')
    adapter=training/adapter_name
    repair_exit=audit/f"repair-{adapter_name.removeprefix('adapter-')}.exit"
    while not repair_exit.exists():
        time.sleep(10)
    assert repair_exit.read_text().strip()=='0'
    assert load(adapter/'adapter-summary.json')['rounds']==2
    progress={}
    def measure(slot,split,bundle):
        attempts=[]
        for number in (1,2,3):
            record=run_attempt(slot,split,bundle,number,attempts[-1]['attempt'] if attempts else None)
            attempts.append(record)
            selected=record if not record['issues'] else None
            progress[slot]={'attempts':attempts,'selected':selected}
            store(audit/'progress.json',progress)
            if selected:
                return selected
        return None
    scores=[]
    for number in (1,2):
        candidate=adapter/f'round-{number}'
        assert file_map(candidate)==load(adapter/'method_evidence'/f'round-{number}-sha256.json')
        record=measure(f'select-r{number:02d}','train',candidate)
        if record:
            scores.append((record['reward'],number,record))
    assert scores, 'No admissible training candidate'
    _,chosen,train=max(scores,key=lambda item:item[:2])
    frozen=root/'skills'
    if not frozen.exists():
        shutil.copytree(adapter/f'round-{chosen}',frozen)
    assert file_map(frozen)==train['bundle_hashes']
    store(audit/'selection.json',{'selected_round':chosen,'train':train['attempt'],
        'rule':'Best admissible A-2023 training accuracy, with ties favoring the later repair round',
        'scores':{f'round-{n}':r['correct'] for _,n,r in scores},'frozen_hashes':file_map(frozen)})
    for split in splits[1:]:
        assert file_map(frozen)==train['bundle_hashes']
        measure(split,split,frozen)
    final={'train':train,**{split:progress[split]['selected'] for split in splits[1:]}}
    store(audit/'campaign-summary.json',{'planned':4,'accepted':sum(v is not None for v in final.values()),'results':final})
    return 0 if all(final.values()) else 1

if __name__ == '__main__':
    sys.exit(main())
