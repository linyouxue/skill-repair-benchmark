"""Execute only the ten independently enumerated stopped-control network ops.

Default is zero calls/writes. No container/image/volume/create/prune operation.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

B = Path(__file__).resolve().parents[2]
ROOT = B.parents[1]
HERE = Path(__file__).resolve().parent
FRESH = B / 'startup_checks/flink-five-control-fresh-20261220-a01'
AUTH = B / 'startup_checks/ROOT_FIVE_CONTROL_EXACT_EXECUTION_APPROVAL.json'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
load = lambda p: json.loads(Path(p).read_bytes())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--execute-approved', action='store_true')
    args = parser.parse_args()
    if not args.execute_approved:
        print(json.dumps({'dry_run': True, 'Docker_calls': 0, 'writes': 0}))
        return
    assert not (HERE / 'FINAL.json').exists()
    a = load(AUTH)
    assert a['root_exact_execution_approved'] is True and a['code_sha256'] == sha(__file__)
    assert sha(FRESH / 'READONLY_PROPOSAL.json') == a['proposal_sha256'] == 'a56664fe25b02909e2686a8e2f8786b94255946f1b5ee49b5fc376b22dfdf0f6'
    assert sha(FRESH / 'inspect_five_controls.py') == '91403f23fdbf743f86660e943bc09b85a3ad0a88fd9e9b1a330c23ce8a67e93e'
    p = load(FRESH / 'READONLY_PROPOSAL.json')
    assert len(p['targets']) == 5 and p['original_source_files'] == 415
    allowed = [cmd[1:] for target in p['targets'] for cmd in target['planned_commands_NOT_EXECUTED']]
    assert allowed == a['exact_commands_without_executable'] and len(allowed) == 10
    helper = {'__file__': str(FRESH / 'inspect_five_controls.py'), '__name__': 'readonly_collector_import'}
    exec(compile((FRESH / 'inspect_five_controls.py').read_bytes(), helper['__file__'], 'exec'), helper)
    projection, is_default = helper['projection'], helper['system_bridge']
    env = dict(os.environ, DOCKER_API_VERSION='1.52')
    counter = 0

    def save(name, value):
        fd = os.open(HERE / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())

    def call(command):
        nonlocal counter
        readonly = command[:2] in (['network', 'ls'], ['network', 'inspect'], ['container', 'inspect']) or command[:1] == ['ps']
        assert readonly or command in allowed
        counter += 1
        save(f'COMMAND_{counter:03}_INTENT.json', {'command': command, 'mutation': not readonly})
        result = subprocess.run(['/usr/local/bin/docker', *command], env=env, capture_output=True, timeout=60)
        save(f'COMMAND_{counter:03}_RESULT.json', {'return_code': result.returncode, 'stdout_sha256': hashlib.sha256(result.stdout).hexdigest(), 'stderr_sha256': hashlib.sha256(result.stderr).hexdigest()})
        assert result.returncode == 0, 'Failed operation; preserve evidence and stop without retry'
        return result.stdout

    def snapshot(label):
        ids = sorted(call(['network', 'ls', '--no-trunc', '--quiet']).decode().split())
        nets = json.loads(call(['network', 'inspect', *ids]))
        cids = sorted(call(['ps', '--all', '--no-trunc', '--quiet']).decode().split())
        cs = json.loads(call(['container', 'inspect', *cids]))
        result = {'network_ids': ids, 'networks': {n['Id']: n for n in nets}, 'all_container_ids': cids,
                  'containers': {c['Id']: projection(c) for c in cs},
                  'references': {nid: [c['Id'] for c in cs if any(v.get('NetworkID') == nid for v in c['NetworkSettings']['Networks'].values())] for nid in ids},
                  'active': [c['Id'] for c in cs if any(c['State'].get(k) for k in ('Running', 'Paused', 'Restarting'))]}
        save('SNAPSHOT_' + label + '.json', result)
        assert not result['active']
        return result

    def default_identity(n):
        return {k: v for k, v in n.items() if k not in ('Id', 'Created', 'Status')}

    def network_identity(n):
        return {k: v for k, v in n.items() if k != 'Status'}

    def optional_status_same(first, second):
        return 'Status' not in first or 'Status' not in second or first['Status'] == second['Status']

    def container_identity(c):
        if c['GraphDriver'] in (None, {'Data': None, 'Name': 'overlayfs'}):
            return {k: v for k, v in c.items() if k not in ('GraphDriver', 'GraphDriverSHA256')}
        return c

    assert sha(FRESH / 'OBSERVATION_RAW.json') == p['raw_observation_sha256']
    raw = load(FRESH / 'OBSERVATION_RAW.json')
    targets = {t['network_id']: t for t in p['targets']}
    detached, removed = [], []
    before = None
    final = {'passed': False, 'model_calls': 0, 'containers_images_volumes_deleted': 0, 'formal_model_approved': False}
    try:
        records = helper['source_records']()
        save('ORIGINAL_415_BEFORE.json', records)
        protected = B / 'install_canaries/flink-query/exact171-20261220-a05'
        protected_before = {f.relative_to(protected).as_posix(): sha(f) for f in protected.rglob('*') if f.is_file()}
        assert len(protected_before) == 75
        save('PROTECTED_75_BEFORE.json', protected_before)
        before = snapshot('000_before')
        defaults = [n for n in before['networks'].values() if is_default(n)]
        assert len(defaults) == 1 and default_identity(defaults[0]) == default_identity(p['system_default_bridge'])
        original_nondefault = set(p['all_actual_network_full_ids']) - {p['system_default_bridge']['Id']}
        assert set(before['network_ids']) - {defaults[0]['Id']} == original_nondefault
        for cid, expected in raw['safe_selected_and_protected_containers'].items():
            assert container_identity(before['containers'][cid]) == container_identity(expected)

        def validate(current):
            current_defaults = [n for n in current['networks'].values() if is_default(n)]
            assert len(current_defaults) == 1 and default_identity(current_defaults[0]) == default_identity(defaults[0])
            assert set(current['network_ids']) - {current_defaults[0]['Id']} == original_nondefault - set(removed)
            assert current['all_container_ids'] == before['all_container_ids']
            for cid, expected in before['containers'].items():
                expected = json.loads(json.dumps(expected))
                expected['NetworkSettingsNetworks'] = {k: v for k, v in expected['NetworkSettingsNetworks'].items() if v.get('NetworkID') not in detached}
                assert container_identity(current['containers'][cid]) == container_identity(expected)
            for nid, net in before['networks'].items():
                if is_default(net) or nid in removed:
                    continue
                assert network_identity(current['networks'][nid]) == network_identity(net)
                # Non-target metadata stays fixed. A detached target's runtime
                # IP-utilization counters may reflect this authorized release;
                # its IPAM configuration/options/ownership remain exact.
                if nid not in detached:
                    assert optional_status_same(current['networks'][nid], net)
            for nid, target in targets.items():
                assert current['references'].get(nid, []) == ([] if nid in detached else [target['container_id']])

        validate(before)
        for index, target in enumerate(p['targets'], 1):
            nid, cid = target['network_id'], target['container_id']
            start = snapshot(f'{index:02}_before'); validate(start)
            assert network_identity(start['networks'][nid]) == network_identity(target['network_full_metadata'])
            assert optional_status_same(start['networks'][nid], target['network_full_metadata'])
            assert start['networks'][nid]['Containers'] == {} and not is_default(start['networks'][nid])
            call(['network', 'disconnect', '--force', nid, cid])
            detached.append(nid)
            after_disconnect = snapshot(f'{index:02}_disconnected'); validate(after_disconnect)
            assert after_disconnect['references'][nid] == []
            call(['network', 'rm', nid])
            removed.append(nid)
            after_remove = snapshot(f'{index:02}_removed'); validate(after_remove)
        assert len(removed) == 5 and len(after_remove['network_ids']) == 21
        assert helper['source_records']() == records
        assert {f.relative_to(protected).as_posix(): sha(f) for f in protected.rglob('*') if f.is_file()} == protected_before
        save('ORIGINAL_415_AFTER.json', records)
        save('PROTECTED_75_AFTER.json', protected_before)
        final.update(passed=True, remaining_network_count=21, all415_and_protected75_unchanged=True,
                     all_containers_retained=True, nine_formal_capacity_arithmetic=30)
    except BaseException as error:
        final.update(error_type=type(error).__name__, error_message=str(error), manual_review_required=True, automatic_retry=False)
    finally:
        final.update(removed_ids=removed, detached_ids=detached, commands_attempted=counter, code_sha256=sha(__file__))
        save('FINAL.json', final)
    print(json.dumps({k: v for k, v in final.items() if k not in ('removed_ids', 'detached_ids')}))
    if not final['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
