"""Explicit no-key native CONNECT/TLS diagnostic; never sends an origin POST.

Default invocation inspects code only. --execute allows twelve fixed logical
connection probes, not HTTP/model calls. Each retains the native 3600-second
connector settings inside a separate 20-second diagnostic cancellation scope.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import ssl
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.gpt52_prebody_connect_retry_candidate import PrebodyConnectRecovery

HELPER_SHA256 = '6b73641864183bc5e6d00ae0233f1edb4dd905fc9a17c273c405aa5de13c7fc9'
ROUTES = (('old_http', 54150), ('jp_https', 64459))
PER_LOGICAL_SECONDS = 20
WHOLE_SECONDS = 300
ROUNDS = 6
TARGET = 'https://maas.tatucloud.com/v1/chat/completions'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def public_config():
    return {'router_settings': {'num_retries': 0}, 'model_list': [
        {'model_name': 'diagnostic-gpt52-' + str(i) + ('-responses-bridge' if i >= 4 else ''),
         'litellm_params': {'model': 'openai/chat_completions/gpt-5.2' if i >= 4 else 'openai/gpt-5.2',
                            'api_base': 'https://maas.tatucloud.com/v1', 'timeout': 3600}}
        for i in range(6)]}


def write(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')


def no_key_environment():
    # Only names/booleans are inspected; values are never copied to evidence.
    forbidden = ('API_KEY', 'AUTH_TOKEN', 'ACCESS_TOKEN', 'BEARER', 'SECRET', 'PASSWORD')
    assert not any(value and any(part in name.upper() for part in forbidden)
                   for name, value in os.environ.items()), 'Run in an env-i environment without credentials'


def connect_only_send(original, events):
    async def guarded(req, connection):
        method = req.method
        events.append({'method': method, 'monotonic': asyncio.get_running_loop().time()})
        if method != 'CONNECT':
            raise RuntimeError('origin_HTTP_send_forbidden_in_connection_only_diagnostic')
        assert req.url.host == 'maas.tatucloud.com' and req.url.port == 443
        assert not any(name.lower() in ('authorization', 'proxy-authorization') for name in req.headers)
        return await original(req, connection)
    return guarded


async def one_probe(label, port, directory):
    import aiohttp
    from aiohttp.client_reqrep import ClientRequest
    from yarl import URL
    loop = asyncio.get_running_loop()
    began = loop.time()
    directory.mkdir(mode=0o700)
    sends, tls_events = [], []
    row = {'route': label, 'port': port, 'pid': os.getpid(), 'unix_time': time.time(),
           'purpose': 'connection-only-diagnostic', 'original_connect_seconds': 3600,
           'original_sock_connect_seconds': 3600, 'diagnostic_cancellation_seconds': PER_LOGICAL_SECONDS,
           'model_requests': 0, 'origin_HTTP_requests': 0, 'target_TLS_verified': False,
           'outcome': 'failed'}
    context = ssl.create_default_context()
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    timeout = aiohttp.ClientTimeout(total=None, connect=3600, sock_connect=3600, sock_read=3600)
    connector = aiohttp.TCPConnector(ssl=context, force_close=True)
    session = aiohttp.ClientSession(connector=connector, timeout=timeout, trust_env=False)
    req = ClientRequest('POST', URL(TARGET), proxy=URL(f'http://127.0.0.1:{port}'),
                        ssl=context, server_hostname='maas.tatucloud.com',
                        data=json.dumps({'model': 'gpt-5.2', 'messages': [
                            {'role': 'user', 'content': 'SYNTHETIC_CONNECTION_ONLY_NOT_SENT'}]}).encode(),
                        loop=loop)
    original_send, original_start_tls = ClientRequest.send, loop.start_tls
    owner = None
    connection = None
    async def tracked_tls(*args, **kwargs):
        event = {'began_monotonic': loop.time(), 'server_hostname': kwargs.get('server_hostname'),
                 'returned': False}
        tls_events.append(event)
        try:
            transport = await original_start_tls(*args, **kwargs)
            event['returned'] = True
            return transport
        except BaseException as exc:
            event['error_class'] = type(exc).__name__
            raise
        finally:
            event['ended_monotonic'] = loop.time()
    try:
        ClientRequest.send = connect_only_send(original_send, sends)
        loop.start_tls = tracked_tls
        owner = PrebodyConnectRecovery(config=public_config(), proxy_url=str(req.proxy),
                                       journal=directory/'RECOVERY_EVENTS.jsonl', approved=True)
        owner.install()
        # connect returns before req.send. We intentionally never call send on
        # the model request; native _create_proxy_connection only sends CONNECT.
        async with asyncio.timeout(PER_LOGICAL_SECONDS):
            connection = await connector.connect(req, traces=[], timeout=timeout)
        transport = connection.transport
        assert transport is not None
        peer = transport.get_extra_info('ssl_object')
        assert peer is not None and peer.context.verify_mode == ssl.CERT_REQUIRED and peer.context.check_hostname
        certificate = peer.getpeercert(binary_form=True)
        assert isinstance(certificate, bytes) and certificate
        assert any(event['returned'] and event['server_hostname'] == 'maas.tatucloud.com' for event in tls_events)
        row.update(outcome='verified_target_TLS_success', target_TLS_verified=True,
                   leaf_certificate_sha256=hashlib.sha256(certificate).hexdigest(), TLS_version=peer.version())
        connection.close()
        row['connection_closed_immediately'] = connection.closed
    except asyncio.CancelledError:
        row['error_class'] = 'CancelledError'
        row['cancellation_propagated'] = True
        raise
    except Exception as exc:
        row['error_class'] = type(exc).__name__
        row['outer_diagnostic_deadline_reached'] = isinstance(exc, TimeoutError) and loop.time()-began >= PER_LOGICAL_SECONDS
    finally:
        if connection is not None:
            connection.close()
        if owner is not None:
            owner.uninstall()
        ClientRequest.send = original_send
        loop.start_tls = original_start_tls
        await session.close()
        row.update(duration_seconds=loop.time()-began, send_events=sends, start_tls_events=tls_events,
                   session_closed=session.closed, connector_closed=connector.closed)
        assert all(event['method'] == 'CONNECT' for event in sends)
        journal = directory/'RECOVERY_EVENTS.jsonl'
        events = [json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
        row['recovery_journal_sha256'] = sha(journal) if journal.exists() else None
        row['connector_attempts'] = sum(event['event'] == 'connect_begin' for event in events)
        assert row['connector_attempts'] <= 3
        assert not any(event['event'] == 'model_send_entered' for event in events)
        row['POST_sends'] = 0
        row['CONNECT_sends'] = len(sends)
        write(directory/'RESULT.json', row)
    return row


async def run(output, *, probe=one_probe):
    assert not output.exists()
    output.mkdir(parents=True, mode=0o700)
    output.chmod(0o700)
    rows = []
    report = {'schema': 'bounded-native-prebody-recovery-diagnostic-v1', 'pid': os.getpid(),
              'purpose': 'connection-only-diagnostic', 'helper_sha256': HELPER_SHA256,
              'driver_sha256': sha(Path(__file__)), 'formal_ready': False, 'model_requests': 0,
              'long_wait_or_model_API_health_proven': False, 'overall_seconds': WHOLE_SECONDS,
              'original_connector_seconds': 3600, 'logical_diagnostic_seconds': PER_LOGICAL_SECONDS}
    try:
        async with asyncio.timeout(WHOLE_SECONDS):
            for ordinal in range(ROUNDS):
                for label, port in ROUTES:
                    row = await probe(label, port, output/f'{ordinal+1:02d}-{label}')
                    rows.append(row)
    finally:
        report['logical_probes_completed'] = len(rows)
        report['connector_attempts'] = sum(row['connector_attempts'] for row in rows)
        assert report['connector_attempts'] <= 36
        report['results'] = rows
        report['routes'] = {label: {'attempted': sum(row['route']==label for row in rows),
            'verified_TLS_successes': sum(row['route']==label and row['target_TLS_verified'] for row in rows)}
            for label, _ in ROUTES}
        report['all_twelve_connection_probes_passed'] = len(rows)==12 and all(row['target_TLS_verified'] for row in rows)
        write(output/'REPORT.json', report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    assert sha(ROOT/'scripts/gpt52_prebody_connect_retry_candidate.py') == HELPER_SHA256
    if not args.execute:
        print(json.dumps({'dry_run': True, 'network_calls': 0, 'routes': ROUTES, 'logical_probes': 12,
                          'max_connector_attempts': 36, 'helper_sha256': HELPER_SHA256}))
        return
    no_key_environment()
    assert args.out is not None, '--out required for explicit execution'
    import uvloop
    report = uvloop.run(run(args.out))
    print(json.dumps({'completed': report['logical_probes_completed'], 'routes': report['routes'],
                      'model_requests': 0, 'formal_ready': False}))


if __name__ == '__main__':
    main()
