import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import campaign

root = campaign.root
audit = root / 'audit'
name = 'skilltta-gpt5.2-reserves-at-risk-calc-3repeats'
deliveries = root / 'deliveries'
package = deliveries / f'.{name}.staging'
final = deliveries / name
progress = campaign.load(audit / 'repeat-three-progress.json')
campaign.verify_exports()
frozen = campaign.load(audit / 'selection.json')['frozen_hashes']
assert campaign.file_map(root / 'skills') == frozen
assert all(len(progress.get(split, {}).get('adopted', [])) == 3 for split in campaign.splits)
assert not final.exists()

previous = deliveries / 'skilltta-gpt5.2-reserves-at-risk-calc'
package.mkdir()
for directory in ('skills', 'audit', 'evidence', 'training-attempts'):
    shutil.copytree(previous / directory, package / directory)
shutil.copy2(previous / 'README.md', package / 'evidence' / 'previous-delivery.md')
shutil.copy2(Path(__file__), package / 'audit')
shutil.copy2(root / 'method_source/repeat_three_resume.py', package / 'audit')
for file in ('repeat-three-resume.log', 'repeat-three-resume.exit', 'repeat-three-progress.json'):
    shutil.copy2(audit / file, package / 'audit')
for split in campaign.splits:
    shutil.copytree(campaign.task_for(split), package / 'task_exports' / split)
    assert campaign.file_map(package / 'task_exports' / split) == campaign.load(audit / 'environment' / split / 'export-hashes.json')

summary = {'method': 'skilltta', 'model': campaign.MODEL, 'endpoint': campaign.BASE_URL,
           'reasoning_effort': 'xhigh', 'agent': 'openhands', 'iterations': 60,
           'frozen_round': 2, 'frozen_hashes': frozen, 'splits': {}}
planned_ids = {row['attempt'] for item in progress.values() for row in item['attempts']}
assert planned_ids <= {path.parent.name for path in (audit / 'attempts').glob('*/review.json')}
historical = []

def collect(attempt):
    attempt_audit = audit / 'attempts' / attempt
    review = campaign.load(attempt_audit / 'review.json')
    assert campaign.sha256(attempt_audit / 'run.log') == review['run_log_sha256']
    source = root / review['run']
    raw = campaign.load(source / 'benchmark_result.json')
    score = campaign.load(source / 'verifier/accuracy.json')
    assert raw['reward'] == score['accuracy']
    evidence = package / 'audit' / 'attempts' / attempt
    shutil.copytree(attempt_audit, evidence, dirs_exist_ok=True)
    split = Path(review['run']).parts[1]
    destination = package / 'runs' / split / attempt
    shutil.copytree(source, destination)
    termination = campaign.rows(source / 'trajectory/acp_trajectory.jsonl')[-1]
    output = {
        'attempt': attempt, 'evidence': evidence.relative_to(package).as_posix(),
        'run': destination.relative_to(package).as_posix(),
        'original_previous_attempt': review['previous_attempt'],
        'issues': review['issues'], 'score': score['correct_items'],
        'total': score['total_items'], 'reward': score['accuracy'],
        'termination': termination,
        'model': raw['model'], 'endpoint': raw['provider_base_url'],
        'reasoning_effort': raw['reasoning_effort'],
        'verifier_exit_on_replay': review.get('verifier_exit'),
        'images_evidence': (evidence / 'actual-images.json').relative_to(package).as_posix(),
        'result': (destination / 'benchmark_result.json').relative_to(package).as_posix(),
        'trajectory': (destination / 'trajectory/acp_trajectory.jsonl').relative_to(package).as_posix(),
    }
    assert (raw['model'], raw['provider_base_url'], raw['reasoning_effort']) == (
        campaign.model, campaign.BASE_URL, 'xhigh')
    assert campaign.file_map(source / 'inputs/skills') == review['bundle_hashes']
    if not review['issues']:
        workbook = destination / 'artifacts/task-output/rar_result.xlsx'
        assert campaign.sha256(workbook) == review['workbook_sha256']
        replay = campaign.load(evidence / 'verifier-replay.json')
        assert replay['exit_code'] == 0
        assert campaign.sha256(evidence / 'verifier-replay.log') == replay['log_sha256']
        assert campaign.load(evidence / 'replay/accuracy.json') == score
        output['workbook'] = workbook.relative_to(package).as_posix()
        output['workbook_sha256'] = review['workbook_sha256']
    return output

for review in sorted((audit / 'attempts').glob('*/review.json')):
    if review.parent.name not in planned_ids:
        historical.append(collect(review.parent.name))
summary['historical_attempts'] = historical

lines = ['# SkillTTA reserves-at-risk-calc', '',
         'Three accepted rollouts per split with the frozen round-2 Skill, OpenHands, '
         'Tatu gpt-5.2@AIHUBMIX-default and xhigh reasoning effort.', '',
         '| Split | Correct items per rollout (out of 43) | Mean accuracy |',
         '| --- | --- | --- |']
holdout = []
for split in campaign.splits:
    group = progress[split]
    attempts = []
    for row in group['attempts']:
        run = collect(row['attempt'])
        run.update({'repetition': row['repetition'], 'retry_of': row['retry_of'],
                    'adopted': row['attempt'] in group['adopted']})
        if run['adopted']:
            assert not run['issues']
            assert campaign.file_map(package / run['run'] / 'inputs/skills') == frozen
        attempts.append(run)
    scores = [row['score'] for row in attempts if row['adopted']]
    accuracy = sum(scores) / (43 * len(scores))
    lines.append(f"| {split} | {', '.join(map(str, scores))} | {accuracy:.2%} |")
    summary['splits'][split] = {'scores': scores, 'mean_accuracy': accuracy, 'attempts': attempts}
    if split != 'train':
        holdout.extend(scores)
summary['holdout'] = {'runs': len(holdout), 'correct': sum(holdout), 'total': 43 * len(holdout),
                      'mean_accuracy': sum(holdout) / (43 * len(holdout))}
lines.extend(['', f"Holdout accuracy across nine rollouts was {sum(holdout)}/{43 * len(holdout)} "
              f"({summary['holdout']['mean_accuracy']:.2%}).", '',
              'summary.json records the selected repetitions, invalid attempts, retry links, '
              'scores, termination states, and packaged evidence paths.',
              'Runs that reached the 60-iteration budget retain the original executor termination state. '
              'Accepted runs have a readable workbook and matching verifier replay. '
              'The previous training candidate is included in the historical records.',
              'task_exports/ contains the exact per-split inputs and verifier. '
              'audit/environment/ contains official reference acceptance evidence.',
              'SHA256SUMS covers all packaged files except itself.', ''])
campaign.store(package / 'summary.json', summary)
(package / 'README.md').write_text('\n'.join(lines))

exporter = root.parent.parent / 'SkillTTA/final-backup/scripts/export_trajectory.py'
python = root.parent.parent / 'shared/.venv/bin/python'
command = [str(python), str(exporter), '--root', str(package)]
subprocess.run([*command, '--dry-run'], check=True)
subprocess.run(command, check=True)
index = campaign.load(package / 'trajectory_timelines/trajectory_timeline_index.json')
assert {row['run_id'] for row in index['trajectories'] if row['label'] == 'after'} >= planned_ids
for row in index['trajectories']:
    for field in ('source', 'output'):
        path = Path(row[field])
        assert not path.is_absolute() and '..' not in path.parts and (package / path).is_file()
with (package / 'SHA256SUMS').open('x') as manifest:
    for file in sorted(package.rglob('*')):
        if file.is_file() and file != package / 'SHA256SUMS':
            with file.open('rb') as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            manifest.write(f'{digest}  {file.relative_to(package).as_posix()}\n')
subprocess.run(['sha256sum', '--check', '--quiet', 'SHA256SUMS'], cwd=package, check=True)
package.rename(final)
print(final)

