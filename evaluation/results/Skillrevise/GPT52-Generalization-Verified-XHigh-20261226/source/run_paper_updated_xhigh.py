"""Paper-anonymizer updated official dataset, retaining the set3 repair protocol."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import fcntl

ROOT = Path.cwd().resolve()
sys.path.insert(0, str(ROOT))
from scripts import run_generalization_set3 as s
from scripts import fetch_generalization_datasets as fetcher

COMMIT = 'dd8d8921e9f47c400704538f816074569bfee0e3'
TASK = 'paper-anonymizer'
GROUPS = ('train', 'group_01', 'group_02', 'group_03')
WORK = Path('/mnt/wsl/skillrevise-e-work')
DATA = WORK / ('paper-data-' + COMMIT[:8])
RUN = WORK / ('paper-xhigh-' + COMMIT[:8])
s.COMMIT, s.DATA, s.RUN = COMMIT, DATA, RUN
s.base.DATA, s.base.RUN = DATA, RUN
s.base.SPLITS = {TASK: list(GROUPS)}


def prepare(task, group, case=None):
    assert task == TASK and group in GROUPS and case is None
    home = RUN / task / group
    target = home / 'tasks' / task
    receipt = home / 'prepared.json'
    if receipt.exists():
        if s.base.hashes(target) != s.base.read(receipt)['task_hashes']:
            raise RuntimeError('Prepared task changed')
        return home
    if target.exists():
        raise RuntimeError('Incomplete export retained: ' + str(target))
    subprocess.run([sys.executable, str(DATA/task/'evaluation/prepare_task.py'),
                    '--split', group, '--output', str(target)], check=True)
    export = s.base.read(target/'EXPORT.json')
    assert export['items'] == dict(zip(GROUPS, (155,179,158,178)))[group], export
    s.base.write(home/'manifest.json', {'tasks': [{'task_id':task,'family':'generalization',
        'instruction': (target/'task.md').read_text(), 'acceptance_criteria': []}]})
    s.base.write(receipt, {'task_hashes':s.base.hashes(target),'commit':COMMIT,'group':group})
    return home


s.prepare_case = prepare
s.prepare_training = lambda task, split: prepare(task, 'train') if split == 'train' else (_ for _ in ()).throw(ValueError('Training split only'))


def fetch():
    if not (DATA/'DOWNLOAD_MANIFEST.json').exists():
        allowed = fetcher.allowed
        fetcher.COMMIT, fetcher.TASKS = COMMIT, (TASK,)
        fetcher.allowed = lambda name: (not name.startswith(('result/', 'tools/','evaluation/results/')) and
            (allowed(name) or name in {'source/snapshot.json','source/README.md'}))
        fetcher.fetch(DATA, os.environ.get('GENERALIZATION_DATA_PROXY',''))
    manifest = s.base.read(DATA/'DOWNLOAD_MANIFEST.json')
    assert manifest['commit'] == COMMIT
    for row in manifest['files']:
        assert hashlib.sha256((DATA/row['path']).read_bytes()).hexdigest() == row['sha256'], row['path']


def repair():
    from scripts.run_pr130_train_xhigh import wire_patch
    from skillrevise.benchmarks.unified_executor_adapter import UnifiedBenchmarkAdapter
    wire_dir = RUN/TASK/'training_wire'
    wire_dir.mkdir(parents=True, exist_ok=True)
    wire_patch(wire_dir)
    execute = UnifiedBenchmarkAdapter._run_condition
    def checked(self, spec, *, skill, condition, stage):
        wire = wire_dir/'upstream_effort.jsonl'
        before = len(wire.read_text().splitlines()) if wire.exists() else 0
        trace = execute(self, spec, skill=skill, condition=condition, stage=stage)
        if not trace.metadata.get('execution_ok'):
            return trace
        primary = trace.metadata['benchmark_result']
        sent = [json.loads(x) for x in wire.read_text().splitlines()[before:]] if wire.exists() else []
        echoes = []
        for line in (Path(primary['result_json']).parent/'trajectory/llm_trajectory.jsonl').read_text().splitlines():
            val = (json.loads(line).get('response',{}).get('body') or {}).get('reasoning')
            if isinstance(val,dict) and val.get('effort'): echoes.append(val['effort'])
        proof = wire_dir/trace.run_id
        proof.mkdir(parents=True,exist_ok=True)
        s.base.write(proof/'upstream_effort.json', sent)
        s.base.write(proof/'xhigh_proof.json', {'wire_count':len(sent),'response_effort_counts':{x:echoes.count(x) for x in set(echoes)}})
        if not sent or not all(x['reasoning_effort']=='xhigh' for x in sent) or set(echoes)!={'xhigh'}:
            raise RuntimeError('Training rollout did not verify xhigh')
        return trace
    UnifiedBenchmarkAdapter._run_condition = checked
    s.repair(TASK)


def main():
    if len(sys.argv)>1:
        if sys.argv[1]=='repair': return repair()
        if sys.argv[1]=='case':
            group,dest = sys.argv[2:]
            return s.raw_run(TASK,group,None,Path(dest),'method-skill','frozen-'+group,RUN/TASK/'frozen_skills')
        if sys.argv[1]=='fetch': return fetch()
        raise ValueError(sys.argv[1])
    RUN.mkdir(parents=True,exist_ok=True)
    with (RUN/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        fetch()
        s.base.write(RUN/'plan.json', {'commit':COMMIT,'task':TASK,'groups':GROUPS,'repeats':3,'effort':'xhigh','selection_on_training_only':True})
        script = str(Path(__file__).resolve())
        subprocess.run([sys.executable,script,'repair'],check=True)
        frozen = RUN/TASK/'frozen_skills'
        expected = s.base.read(RUN/TASK/'freeze.json')['bundle_hashes']
        rows=[]
        for group in GROUPS:
            for n in range(1,4):
                assert s.base.hashes(frozen)==expected
                dest=RUN/TASK/'repeats'/group/f'repeat_{n:02d}'/'single'
                if not (dest/'evaluation.json').exists():
                    subprocess.run([sys.executable,script,'case',group,str(dest)],check=True)
                row=s.base.read(dest/'evaluation.json')
                rows.append({'group':group,'repeat':n,'reward':row['result']['reward'],'rollout_id':row['rollout_id']})
                s.base.write(RUN/'progress.json',rows)
        print('DONE: all 12 updated paper evaluations valid',flush=True)


if __name__ == '__main__': main()
