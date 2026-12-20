"""No-network negative controls for fixed historical connection revalidation."""
import copy
import importlib.util
import json
from pathlib import Path
import socket
import subprocess
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
script = ROOT / 'scripts/revalidate_gpt52_connection_probe.py'
spec = importlib.util.spec_from_file_location('fixed_connection_parser', script)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
events = [json.loads(line) for line in (m.PROBE/'upstream-connection/PRE_SHUTDOWN_EVENTS.jsonl').read_text().splitlines()]
review = m.load(m.PROBE/'upstream-connection/PRE_SHUTDOWN_REVIEW.json')
attempts = []


def deny(*args, **kwargs):
    attempts.append(True)
    raise AssertionError('No network/subprocess allowed')


with patch.object(socket.socket,'connect',deny), patch.object(socket.socket,'connect_ex',deny), patch.object(socket,'getaddrinfo',deny), patch.object(subprocess,'Popen',deny):
    assert len(m.correlate(events,review)) == 2
    rejected = []
    for name in ['model_hash','extra_hash','extra_header','extra_bytes','duplicate_model','wrong_pid','pool_reuse','lost_missing','late_lost','connection_reused','extra_duplicate','sdk_retry']:
        data = copy.deepcopy(events)
        if name == 'model_hash': data[3]['body_sha256'] = '0'*64
        elif name == 'extra_hash': data[2]['body_sha256'] = '0'*64
        elif name == 'extra_header': data[2]['connection'] = ['close']
        elif name == 'extra_bytes': data[2]['body_bytes'] = 0
        elif name == 'duplicate_model': data[2].update(body_sha256=data[3]['body_sha256'],body_bytes=data[3]['body_bytes'],connection=['close'])
        elif name == 'wrong_pid': data[5]['pid'] = 99999
        elif name == 'pool_reuse': data[4]['pool_retained'] = True
        elif name == 'lost_missing': data.pop(5)
        elif name == 'late_lost': data[-1]['unix_time'] = review['cutoff_unix_time']+1
        elif name == 'connection_reused': data[8]['connection_id'] = data[3]['connection_id']
        elif name == 'extra_duplicate': data.insert(3,copy.deepcopy(data[2]))
        elif name == 'sdk_retry': data[1]['sdk_max_retries'] = 1
        try:
            m.correlate(data,review)
        except AssertionError:
            rejected.append(name)
        else:
            raise AssertionError('Negative accepted: '+name)
    m.validate()
    assert not attempts
print(json.dumps({'passed':True,'real_model_requests':0,'network_or_subprocess_attempts':0,
    'negative_controls_rejected':rejected,'canonical_or_originals_modified':False,'parser_sha256':m.sha(script)}))
