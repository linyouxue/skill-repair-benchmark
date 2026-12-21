import sys
import campaign

root = campaign.root
audit = root / 'audit'
bundle = root / 'skills'
assert campaign.MODEL == 'gpt-5.2@AIHUBMIX-default'
assert campaign.file_map(bundle) == campaign.load(audit / 'selection.json')['frozen_hashes']
campaign.verify_exports()

slots = [('group_01', 'group_01'), ('group_02', 'group_02'), ('group_03', 'group_03'), ('select-r02', 'train')]
summary = {}
for slot, split in slots:
    adopted = []
    pending_retry = None
    attempts = []
    for number in range(1, 7):
        attempt_id = f'skilltta-rar-{slot}-a{number:02d}'
        directory = audit / 'attempts' / attempt_id
        review = directory / 'review.json'
        if review.exists():
            record = campaign.load(review)
        elif directory.exists():
            raise RuntimeError(f'Attempt requires inspection before resuming: {attempt_id}')
        else:
            record = campaign.run_attempt(slot, split, bundle, number, pending_retry)
        attempts.append({'attempt': attempt_id, 'repetition': len(adopted) + 1,
                         'retry_of': pending_retry, 'issues': record['issues'],
                         'correct': record.get('correct')})
        if record['issues']:
            pending_retry = attempt_id
        else:
            assert record['bundle_hashes'] == campaign.file_map(bundle)
            adopted.append(attempt_id)
            pending_retry = None
        summary[split] = {'adopted': adopted, 'attempts': attempts}
        campaign.store(audit / 'repeat-three-progress.json', summary)
        if len(adopted) == 3:
            break

sys.exit(0 if all(len(result['adopted']) == 3 for result in summary.values()) else 1)
