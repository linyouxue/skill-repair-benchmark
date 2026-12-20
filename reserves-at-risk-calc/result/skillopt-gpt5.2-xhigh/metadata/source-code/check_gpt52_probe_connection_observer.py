"""Two-request observer mock: real SDK construction, fake aiohttp lifecycle."""
import os
assert os.environ.get('SKILLOPT_SYNTHETIC_ENV_ONLY') == '1'
os.environ['LITELLM_LOCAL_MODEL_COST_MAP'] = 'True'
os.environ['PYTHON_DOTENV_DISABLED'] = '1'
import asyncio
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import socket
import ssl
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'skill-repair-benchmark/src'))
OUT = Path(__file__).with_name('connection-observer-candidate')
ATTEMPTS = []
SECRETS = []
FAKE_KEY = 'SYNTHETIC_OBSERVER_KEY_NOT_FOR_EXPORT'


def deny(*args, **kwargs):
    ATTEMPTS.append(True)
    raise AssertionError('Real socket forbidden')


def guard(event, args):
    if event == 'open' and isinstance(args[0], (str, bytes, os.PathLike)):
        p = Path(os.fsdecode(args[0]))
        if p.name in {'.env', 'keys.env', '.netrc', 'credentials', 'token'} or str(p).startswith(str(ROOT / '.local')):
            SECRETS.append(True)
            raise AssertionError('Private credentials/config forbidden')


sys.addaudithook(guard)
socket.socket.connect = deny
socket.socket.connect_ex = deny
socket.getaddrinfo = deny
import httpx
import openai
from aiohttp.client_reqrep import ClientRequest
from aiohttp.connector import BaseConnector
from aiohttp.client_proto import ResponseHandler
from multidict import CIMultiDict
from yarl import URL
from scripts.gpt52_probe_connection_observer import ProbeConnectionObserver, evaluate_events


async def main():
    OUT.mkdir(mode=0o700, exist_ok=True)
    OUT.chmod(0o700)
    directory = OUT / ('mock-child-events-' + str(os.getpid()))
    observer = ProbeConnectionObserver(directory, purpose='provider-diagnostic', synthetic=True)
    sends = []
    async def original_aiohttp_send(request, connection):
        return None
    def original_release(connector, key, protocol, *, should_close=False):
        return None
    def original_lost(protocol, error):
        return None
    async def fake_httpx_send(client, request, *args, **kwargs):
        sends.append(True)
        class FakeProtocol:
            pass
        protocol = FakeProtocol()
        connection = SimpleNamespace(protocol=protocol)
        backend_request = SimpleNamespace(url=URL(str(request.url)), headers=CIMultiDict(request.headers.multi_items()),
            body=SimpleNamespace(_value=request.content))
        await ClientRequest.send(backend_request, connection)
        BaseConnector._release(SimpleNamespace(_conns={}), object(), protocol)
        ResponseHandler.connection_lost(protocol, None)
        return httpx.Response(200, request=request, json={'id':'chatcmpl-synthetic-observer','object':'chat.completion','created':0,'model':'gpt-5.2',
            'choices':[{'index':0,'message':{'role':'assistant','content':'OK'},'finish_reason':'stop'}],
            'usage':{'prompt_tokens':1,'completion_tokens':1,'total_tokens':2}})
    with patch.object(ClientRequest, 'send', original_aiohttp_send), patch.object(BaseConnector, '_release', original_release), patch.object(ResponseHandler, 'connection_lost', original_lost), patch.object(httpx.AsyncClient, 'send', fake_httpx_send):
        observer.install()
        async with openai.AsyncOpenAI(api_key=FAKE_KEY, base_url='https://maas.tatucloud.com/v1', timeout=3600,
                                     max_retries=0, http_client=httpx.AsyncClient(trust_env=False)) as client:
            for i in range(2):
                result = await client.chat.completions.create(model='gpt-5.2', messages=[{'role':'user','content':'Synthetic lifecycle '+str(i)}],
                    reasoning_effort='xhigh', max_completion_tokens=128, extra_headers={'Connection':'close'})
                assert result.choices[0].message.content == 'OK'
        cutoff = time.time()
        events = deepcopy(observer.events)
        good = evaluate_events(events, cutoff_unix_time=cutoff)
        assert good['observability_contract_passed'] and not good['actual_client_connection_lifecycle_observed'] and good['synthetic']
        for mode in ('missing_lost','pool_reused','connection_reused','shutdown_close_only','body_mismatch','only_httpx_closed'):
            bad = deepcopy(events)
            if mode == 'missing_lost':
                bad = [e for e in bad if e['kind'] != 'aiohttp_connection_lost']
            elif mode == 'pool_reused':
                for event in bad:
                    if event['kind'] == 'aiohttp_released':event['pool_retained'] = True
            elif mode == 'shutdown_close_only':
                for event in bad:
                    if event['kind'] == 'aiohttp_connection_lost':event['unix_time'] = cutoff + 10
            elif mode == 'connection_reused':
                for event in bad:
                    if event.get('connection_id') == 'connection-2':event['connection_id'] = 'connection-1'
            elif mode == 'body_mismatch':
                next(e for e in bad if e['kind'] == 'aiohttp_outbound')['body_sha256'] = '0'*64
            else:
                bad = [e for e in bad if e['kind'] in ('observer_installed','sdk_prepared')]
                bad.append({'kind':'httpx_response_is_closed','unix_time':cutoff,'pid':os.getpid(),'synthetic':True,'value':True})
            assert not evaluate_events(bad, cutoff_unix_time=cutoff)['observability_contract_passed'],mode
        # The child observer never sends a third request when its two-call
        # diagnostic cap is exceeded at SDK preparation.
        try:
            observer.sdk_prepared(httpx.Request('POST','https://maas.tatucloud.com/v1/chat/completions', json={'model':'gpt-5.2'}),0)
        except AssertionError:
            cap_rejected = True
        else:
            raise AssertionError('Two-call diagnostic cap missing')
        observer.uninstall()
        assert not getattr(openai.AsyncOpenAI._build_request, '_skillopt_two_probe_observer', False)
        assert ClientRequest.send is original_aiohttp_send and BaseConnector._release is original_release and ResponseHandler.connection_lost is original_lost
    observer.close()
    # Exercise the real native HTTPX->aiohttp forwarding method against a fake
    # ClientSession, so no connector/DNS/socket is entered.
    from litellm.llms.custom_httpx.aiohttp_transport import LiteLLMAiohttpTransport
    forwarded = {}
    sentinel_response = object()
    class FakeContext:
        async def __aenter__(self):
            return sentinel_response
    class FakeSession:
        def request(self, **kwargs):
            forwarded.update(kwargs)
            return FakeContext()
    session = FakeSession()
    context = ssl.create_default_context()
    native = LiteLLMAiohttpTransport(client=session, ssl_verify=context)
    prepared = httpx.Request('POST', 'https://maas.tatucloud.com/v1/chat/completions',
        headers={'Connection':'close','Authorization':'Bearer '+FAKE_KEY}, json={'model':'gpt-5.2','synthetic':True})
    response = await native._make_aiohttp_request(session, prepared,
        {'connect':3600,'read':3600,'write':3600,'pool':3600}, None, None, context)
    assert response is sentinel_response and forwarded['headers'].get_list('connection') == ['close']
    assert forwarded['data'] == prepared.content and forwarded['ssl'] is context
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    assert forwarded['timeout'].sock_read == 3600 and forwarded['allow_redirects'] is False
    raw = (directory/'UPSTREAM_CONNECTION_EVENTS.jsonl').read_text()
    assert FAKE_KEY not in raw and 'Authorization' not in raw and 'Synthetic lifecycle' not in raw
    assert not ATTEMPTS and not SECRETS and len(sends)==2
    report = {'passed':True,'synthetic_only':True,'actual_network_or_model_requests':0,'socket_attempts':0,'credential_reads':0,
        'real_sdk_builds':2,'fake_aiohttp_lifecycles':2,'two_call_cap_rejected':cap_rejected,
        'observer_uninstall_restores_original_methods':True,
        'sdk_and_actual_aiohttp_header_body_hashes_match':True,
        'real_native_aiohttp_forwarder_preserves_connection_body_tls_timeout':True,
        'release_without_connection_lost_rejected':True,'pool_reuse_rejected':True,'shutdown_only_close_rejected':True,
        'same_opaque_connection_reuse_rejected':True,
        'httpx_is_closed_alone_rejected':True,'actual_connection_closure_proven':False,
        'observer_source_sha256':hashlib.sha256((ROOT/'scripts/gpt52_probe_connection_observer.py').read_bytes()).hexdigest(),
        'test_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'real_probe_or_formal_approved':False,'evaluation':good}
    path = OUT/'OFFLINE_OBSERVER_CHECKS.json';path.write_text(json.dumps(report,indent=2)+'\n');path.chmod(0o600)
    print(json.dumps({'passed':True,'real_sdk_builds':2,'actual_network_or_model_requests':0,'actual_connection_closure_proven':False}))


if __name__ == '__main__':
    asyncio.run(main())
