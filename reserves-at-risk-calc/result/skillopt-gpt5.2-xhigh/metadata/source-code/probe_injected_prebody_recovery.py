"""Opt-in artificial pre-body EOF/RST recovery proof; zero origin HTTP.

A temporary loopback CONNECT bridge injects exactly one handshake fault per
case, then transparently tunnels later connections to the owned HTTP proxy.
No TLS decryption, credential access, traffic payload logging or model calls.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import socket
import struct
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import probe_prebody_connection_recovery as probe

PROBE_SHA256 = '89b28e165b2592d6ad70874a5061d83ae60b3dbb86c1e70f462b315086e7899b'
HELPER_SHA256 = '6b73641864183bc5e6d00ae0233f1edb4dd905fc9a17c273c405aa5de13c7fc9'
UPSTREAM = ('127.0.0.1', 54150)
CASES = ('artificial_eof', 'artificial_rst')


def check_connect(header):
    if len(header) > 4096 or not header.endswith(b'\r\n\r\n'):
        raise ValueError('invalid_connect_header')
    lines = header.split(b'\r\n')
    if lines[0] != b'CONNECT maas.tatucloud.com:443 HTTP/1.1':
        raise ValueError('only_fixed_target_connect_allowed')
    for line in lines[1:]:
        if line.split(b':', 1)[0].strip().lower() in (b'authorization', b'proxy-authorization'):
            raise ValueError('credentials_forbidden')


class InjectionBridge:
    def __init__(self, mode):
        assert mode in CASES
        self.mode, self.accepted, self.injected = mode, 0, False
        self.events, self.tasks, self.writers = [], set(), set()
        self.server = None

    def event(self, phase, **safe):
        self.events.append({'phase': phase, 'monotonic': asyncio.get_running_loop().time(), **safe})

    async def start(self):
        self.server = await asyncio.start_server(self.accept, '127.0.0.1', 0, limit=8192)
        assert len(self.server.sockets) == 1
        return self.server.sockets[0].getsockname()[1]

    async def accept(self, reader, writer):
        task = asyncio.current_task()
        self.tasks.add(task)
        self.writers.add(writer)
        ordinal = self.accepted = self.accepted + 1
        self.event('accepted', ordinal=ordinal)
        try:
            assert ordinal <= 3, 'max_three_bridge_connections'
            header = await reader.readuntil(b'\r\n\r\n')
            check_connect(header)
            self.event('CONNECT_scope_verified', ordinal=ordinal)
            if ordinal == 1:
                writer.write(b'HTTP/1.1 200 Connection established\r\n\r\n')
                await writer.drain()
                # Wait for one opaque TLS byte after CONNECT200, then discard
                # it. No handshake parsing, decryption or contents retained.
                await reader.readexactly(1)
                self.event('artificial_fault_after_first_TLS_byte', ordinal=ordinal, mode=self.mode)
                if self.mode == 'artificial_rst':
                    owned_socket = writer.get_extra_info('socket')
                    assert owned_socket is not None
                    owned_socket.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))
                    writer.transport.abort()
                else:
                    writer.close()
                self.injected = True
                return
            upstream_reader, upstream_writer = await asyncio.open_connection(*UPSTREAM)
            self.writers.add(upstream_writer)
            upstream_writer.write(header)
            await upstream_writer.drain()
            self.event('transparent_tunnel_started', ordinal=ordinal)
            async def relay(source, target):
                while chunk := await source.read(65536):
                    target.write(chunk)
                    await target.drain()
            left = asyncio.create_task(relay(reader, upstream_writer))
            right = asyncio.create_task(relay(upstream_reader, writer))
            try:
                await asyncio.wait((left, right), return_when=asyncio.FIRST_COMPLETED)
            finally:
                for child in (left, right):
                    if not child.done(): child.cancel()
                await asyncio.gather(left, right, return_exceptions=True)
                upstream_writer.close()
                try: await upstream_writer.wait_closed()
                except (ConnectionError, OSError): pass
                self.writers.discard(upstream_writer)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.event('bridge_error', ordinal=ordinal, error_class=type(exc).__name__)
        finally:
            writer.close()
            try: await writer.wait_closed()
            except (ConnectionError, OSError): pass
            self.writers.discard(writer)
            self.tasks.discard(task)
            self.event('connection_closed', ordinal=ordinal)

    async def close(self):
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()
        for writer in list(self.writers): writer.close()
        for task in list(self.tasks): task.cancel()
        if self.tasks: await asyncio.gather(*list(self.tasks), return_exceptions=True)
        self.event('bridge_closed', listener_closed=self.server is None or not self.server.is_serving(),
                   remaining_handlers=len(self.tasks), remaining_writers=len(self.writers))


async def one_case(mode, directory):
    directory.mkdir(mode=0o700)
    bridge = InjectionBridge(mode)
    row = {'case': mode, 'fault_origin': 'artificial_local_injection', 'natural_failure_observed': None,
           'model_requests': 0, 'origin_HTTP_requests': 0, 'passed': False}
    try:
        port = await bridge.start()
        result = await probe.one_probe(mode, port, directory/'native-probe')
        journal = directory/'native-probe/RECOVERY_EVENTS.jsonl'
        events = [json.loads(line) for line in journal.read_text().splitlines()]
        begins = [e for e in events if e['event']=='connect_begin']
        failures = [e for e in events if e['event']=='connect_failed']
        returns = [e for e in events if e['event']=='connect_returned']
        additional = max(0, len(failures)-1)
        row.update(additional_non_injected_failed_attempts=additional, natural_failure_observed=bool(additional),
                   non_injected_failure_cause='Unknown; failures beyond the deliberate first injection are not attributed to a remote cause.' if additional else None)
        assert bridge.injected and 2 <= bridge.accepted <= 3
        assert len(begins) == len(failures)+1 and len(returns)==1
        assert begins[0]['attempt']==1 and failures[0]['attempt']==1 and returns[0]['attempt'] in (2,3)
        assert len({e['request_ordinal'] for e in begins})==1
        assert all(e['original_connect_budget_seconds']==3600 for e in begins)
        assert result['target_TLS_verified'] and result['POST_sends']==0 and result['CONNECT_sends']==bridge.accepted
        assert result['connection_closed_immediately'] and result['session_closed'] and result['connector_closed']
        row.update(passed=True, logical_probe_result=result, recovery_journal_sha256=probe.sha(journal),
                   failed_attempt_error_classes=[e['error_class'] for e in failures])
    except asyncio.CancelledError:
        row['error_class'] = 'CancelledError'
        raise
    except Exception as exc:
        row['error_class'] = type(exc).__name__
    finally:
        await bridge.close()
        row['bridge_events'] = bridge.events
        row['accepted_connections'] = bridge.accepted
        row['artificial_fault_injected'] = bridge.injected
        row['all_bridge_connections_closed'] = not bridge.tasks and not bridge.writers
        row['passed'] = row['passed'] and row['all_bridge_connections_closed']
        probe.write(directory/'CASE_RESULT.json', row)
    return row


async def run(output):
    assert not output.exists()
    output.mkdir(parents=True, mode=0o700)
    output.chmod(0o700)
    report = {'schema': 'artificial-native-prebody-recovery-proof-v1', 'model_requests': 0,
              'origin_HTTP_requests': 0, 'formal_ready': False, 'natural_failure_observed': None,
              'long_wait_or_model_API_health_proven': False, 'driver_sha256': probe.sha(__file__),
              'probe_sha256': PROBE_SHA256, 'helper_sha256': HELPER_SHA256,
              'started_unix_time': time.time(), 'cases': []}
    try:
        async with asyncio.timeout(60):
            for mode in CASES:
                report['cases'].append(await one_case(mode, output/mode))
    finally:
        report['accepted_connections'] = sum(row['accepted_connections'] for row in report['cases'])
        assert report['accepted_connections'] <= 6
        report['additional_non_injected_failed_attempts'] = sum(row.get('additional_non_injected_failed_attempts', 0) for row in report['cases'])
        observed = [row.get('natural_failure_observed') for row in report['cases']]
        report['natural_failure_observed'] = True if any(value is True for value in observed) else (False if len(observed)==2 and all(value is False for value in observed) else None)
        report['both_artificial_cases_passed'] = len(report['cases'])==2 and all(row['passed'] for row in report['cases'])
        probe.write(output/'REPORT.json', report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    assert probe.sha(ROOT/'scripts/probe_prebody_connection_recovery.py')==PROBE_SHA256
    assert probe.sha(ROOT/'scripts/gpt52_prebody_connect_retry_candidate.py')==HELPER_SHA256
    if not args.execute:
        print(json.dumps({'dry_run': True, 'network_calls': 0, 'artificial_cases': CASES,
                          'max_connections': 6, 'overall_seconds': 60, 'model_requests': 0}))
        return
    probe.no_key_environment()
    assert args.out is not None
    import uvloop
    report = uvloop.run(run(args.out))
    print(json.dumps({'both_artificial_cases_passed': report['both_artificial_cases_passed'],
                      'accepted_connections': report['accepted_connections'], 'formal_ready': False}))


if __name__ == '__main__':
    main()
