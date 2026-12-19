"""Recovery05 offline actual Router/Responses/SDK/HTTPX + fake aiohttp seam.

Requires env-i synthetic sentinel; never loads real env/config or opens sockets.
"""
import os
assert os.environ.get('SKILLOPT_SYNTHETIC_ENV_ONLY') == '1'
os.environ['PYTHON_DOTENV_DISABLED'] = '1'
os.environ['LITELLM_LOCAL_MODEL_COST_MAP'] = 'True'
FAKE_KEY='SYNTHETIC_RECOVERY05_KEY_NOT_FOR_EXPORT'
for k in ('AI360_API_KEY','OPENAI_API_KEY'):os.environ[k]=FAKE_KEY
for k in ('AI360_BASE_URL','OPENAI_BASE_URL'):os.environ[k]='https://maas.tatucloud.com/v1'
import asyncio
from copy import deepcopy
import hashlib
import json
import logging
from pathlib import Path
import socket
import platform
import ssl
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'skill-repair-benchmark/src'))
OUT=ROOT/'experiments/gpt52-generalization-xhigh-20261219/startup_checks/recovery05-observer-candidate'
ATTEMPTS=[];PRIVATE=[]
def deny(*a,**k):
    import traceback
    ATTEMPTS.append([x.name for x in traceback.extract_stack()[-7:]]);raise AssertionError('network/subprocess forbidden')
def audit(event,args):
    if event=='open' and isinstance(args[0],(str,bytes,os.PathLike)):
        p=Path(os.fsdecode(args[0]))
        if p.name in {'.env','keys.env','.netrc','credentials','token'} or str(p).startswith(str(ROOT/'.local')):
            PRIVATE.append(True);raise AssertionError('private source forbidden')
sys.addaudithook(audit)
# SDK user-agent construction may call Darwin uname -p; deterministic test-only
# processor metadata avoids a subprocess while preserving request serializers.
platform._Processor.from_subprocess=lambda:'synthetic-offline'
platform.platform=lambda *a,**k:'synthetic-offline-platform'
socket.socket.connect=deny;socket.socket.connect_ex=deny;socket.getaddrinfo=deny;subprocess.Popen=deny
import httpx
import openai
from aiohttp.client_reqrep import ClientRequest
from aiohttp.connector import BaseConnector
from aiohttp.client_proto import ResponseHandler
from multidict import CIMultiDict
from yarl import URL
# Prove both modules have no default monkeypatch side effects.
original_methods=(openai.AsyncOpenAI._build_request,ClientRequest.send,BaseConnector._release,ResponseHandler.connection_lost)
from scripts.gpt52_probe_connection_observer_v2 import ProbeConnectionObserver,evaluate_events
from scripts.gpt52_probe_connection_observer import evaluate_events as old_evaluate
from scripts.gpt52_recovery05_probe_profiles import build_recovery05_probe_profiles,PADDING_ASCII_BYTES
assert original_methods==(openai.AsyncOpenAI._build_request,ClientRequest.send,BaseConnector._release,ResponseHandler.connection_lost)
import litellm
from litellm import Router
from litellm.llms.custom_httpx.aiohttp_transport import LiteLLMAiohttpTransport
from benchflow.providers import litellm_config,litellm_runtime
from scripts.gpt52_gateway_timeout import apply_gpt52_gateway_timeout
from scripts.gpt52_gateway_connection_policy import install_gpt52_gateway_connection_policy
logging.disable(logging.CRITICAL);litellm.suppress_debug_info=True


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


async def main():
    OUT.mkdir(mode=0o700,exist_ok=True);OUT.chmod(0o700)
    protected=[ROOT/p for p in ('scripts/gpt52_probe_connection_observer.py','scripts/gpt52_probe_observer_runtime.py','scripts/gpt52_gateway_timeout.py','scripts/gpt52_gateway_connection_policy.py')]
    before={str(p.relative_to(ROOT)):sha(p) for p in protected}
    litellm.callbacks=[];litellm.success_callback=[];litellm.failure_callback=[];litellm.input_callback=[];litellm.drop_params=True
    apply_gpt52_gateway_timeout();install_gpt52_gateway_connection_policy()
    route=litellm_config.resolve_litellm_route('ai360/gpt-5.2',{'AI360_API_KEY':FAKE_KEY,'AI360_BASE_URL':'https://maas.tatucloud.com/v1','AI360_MODEL':'gpt-5.2'})
    config=litellm_config.litellm_proxy_config(route,master_key='SYNTHETIC_MASTER_NOT_FOR_EXPORT')
    assert len(config['model_list'])==6 and litellm_runtime.litellm_proxy_config is litellm_config.litellm_proxy_config
    profiles=build_recovery05_probe_profiles(route);assert len(profiles)==2
    assert profiles[0][0]=='/v1/chat/completions' and profiles[1][0]=='/v1/responses'
    content=profiles[1][1]['input'][0]['content'];assert content.isascii() and 'A'*81920 in content and content.endswith('Reply only OK.') and PADDING_ASCII_BYTES==81920
    assert all('stream' not in b for _,b in profiles)
    directory=OUT/('mock-child-events-'+str(os.getpid()))
    observer=ProbeConnectionObserver(directory,purpose='provider-diagnostic',synthetic=True)
    captures=[];passthrough=[];forwarded=[];protocol_refs=[]
    class Protocol:pass
    async def original_send(req,conn):passthrough.append(req.method);return None
    def original_release(*a,**k):return None
    def original_lost(*a,**k):return None
    async def fake_httpx(client,request,*args,**kwargs):
        assert request.method=='POST' and request.url.host=='maas.tatucloud.com' and request.url.path=='/v1/chat/completions'
        body=json.loads(request.content)
        assert body['model']=='gpt-5.2' and body['reasoning_effort']=='xhigh' and body['max_completion_tokens']==128 and body.get('stream',False) is False
        assert request.extensions['timeout']=={'connect':3600,'read':3600,'write':3600,'pool':3600}
        assert request.headers.get_list('connection')==['close']
        transport=client._transport;assert isinstance(transport,LiteLLMAiohttpTransport)
        context=transport._ssl_verify;assert isinstance(context,ssl.SSLContext) and context.verify_mode==ssl.CERT_REQUIRED and context.check_hostname
        captures.append({'body_sha256':hashlib.sha256(request.content).hexdigest(),'body_bytes':len(request.content),'model':body['model'],'reasoning_effort':body['reasoning_effort'],'max_completion_tokens':body['max_completion_tokens'],'stream':body.get('stream',False),'timeout':deepcopy(request.extensions['timeout'])})
        p=Protocol();protocol_refs.append(p);conn=SimpleNamespace(protocol=p)
        class FakeContext:
            async def __aenter__(self):
                # These setup requests genuinely pass through the send wrapper,
                # but cannot assign observer IDs or record model sends/lifecycle.
                for method in ('CONNECT','GET'):
                    setup=SimpleNamespace(method=method,url=URL(str(request.url)),headers=CIMultiDict(),body=SimpleNamespace(_value=None))
                    await ClientRequest.send(setup,SimpleNamespace(protocol=Protocol()))
                req=SimpleNamespace(method='POST',url=URL(str(request.url)),headers=CIMultiDict(request.headers.multi_items()),body=SimpleNamespace(_value=request.content))
                await ClientRequest.send(req,conn)
                BaseConnector._release(SimpleNamespace(_conns={}),object(),p)
                ResponseHandler.connection_lost(p,None)
                return object()
        class FakeSession:
            def request(self,**kw):
                assert kw['method']=='POST' and kw['data']==request.content and kw['headers'].get_list('connection')==['close'] and kw['ssl'] is context and kw['timeout'].sock_read==3600 and kw['allow_redirects'] is False
                forwarded.append(True);return FakeContext()
        await transport._make_aiohttp_request(FakeSession(),request,request.extensions['timeout'],None,None,context)
        return httpx.Response(200,request=request,json={'id':'chatcmpl-synthetic-r05','object':'chat.completion','created':0,'model':'gpt-5.2','choices':[{'index':0,'message':{'role':'assistant','content':'OK'},'finish_reason':'stop'}],'usage':{'prompt_tokens':1,'completion_tokens':1,'total_tokens':2}})
    with patch.object(ClientRequest,'send',original_send),patch.object(BaseConnector,'_release',original_release),patch.object(ResponseHandler,'connection_lost',original_lost),patch.object(httpx.Client,'send',deny),patch.object(httpx.AsyncClient,'send',fake_httpx):
        observer.install()
        router=Router(model_list=deepcopy(config['model_list']),**config['router_settings'])
        for endpoint,payload in profiles:
            if endpoint=='/v1/chat/completions':
                result=await router.acompletion(**payload);assert result.choices[0].message.content=='OK'
            else:
                result=await router.aresponses(**payload);assert result.status=='completed' and result.output
        assert len(captures)==2 and captures[1]['body_bytes']>65536 and len(forwarded)==2
        cutoff=time.time();events=deepcopy(observer.events)
        good=evaluate_events(events,cutoff_unix_time=cutoff);legacy=old_evaluate(events,cutoff_unix_time=cutoff)
        assert good['observability_contract_passed'] and legacy['observability_contract_passed'] and good['synthetic'] and not good['actual_client_connection_lifecycle_observed']
        assert [e['method'] for e in events if e['kind'] in ('sdk_prepared','aiohttp_outbound')]==['POST']*4
        assert passthrough==['CONNECT','GET','POST']*2 and observer.connection_count==2
        # NonPOST and wrongtarget SDK/AIOHTTP calls neither count nor consume cap.
        count=len(observer.events)
        for method,url in [('GET','https://maas.tatucloud.com/v1/chat/completions'),('CONNECT','https://maas.tatucloud.com/v1/chat/completions'),('POST','https://other.invalid/v1/chat/completions'),('POST','https://maas.tatucloud.com/other')]:
            req=httpx.Request(method,url,content=b'not json');observer.sdk_prepared(req,0)
            observer.aiohttp_outbound(SimpleNamespace(method=method,url=URL(url)),SimpleNamespace(protocol=Protocol()))
        assert len(observer.events)==count and len(observer.requests)==2
        # Correct target but other model is ignored before consuming the cap.
        observer.sdk_prepared(httpx.Request('POST','https://maas.tatucloud.com/v1/chat/completions',json={'model':'other'}),0)
        try:observer.sdk_prepared(httpx.Request('POST','https://maas.tatucloud.com/v1/chat/completions',json={'model':'gpt-5.2'}),0)
        except AssertionError:cap=True
        else:raise AssertionError('cap missing')
        negatives=[]
        for mode in ('missing_lost','pool_reused','same_connection','after_cutoff','body_hash','body_bytes','wrong_method','missing_method','duplicate_send','wrong_pid','no_connection_header','httpx_closed_only'):
            bad=deepcopy(events)
            if mode=='missing_lost':bad=[e for e in bad if e['kind']!='aiohttp_connection_lost']
            elif mode=='pool_reused':
                for e in bad:
                    if e['kind']=='aiohttp_released':e['pool_retained']=True
            elif mode=='same_connection':
                for e in bad:
                    if e.get('connection_id')=='connection-2':e['connection_id']='connection-1'
            elif mode=='after_cutoff':
                for e in bad:
                    if e['kind']=='aiohttp_connection_lost':e['unix_time']=cutoff+5
            elif mode in ('body_hash','body_bytes','wrong_method','missing_method','wrong_pid','no_connection_header'):
                e=next(e for e in bad if e['kind']=='aiohttp_outbound')
                if mode=='body_hash':e['body_sha256']='0'*64
                elif mode=='body_bytes':e['body_bytes']+=1
                elif mode=='wrong_method':e['method']='CONNECT'
                elif mode=='missing_method':e.pop('method')
                elif mode=='wrong_pid':e['pid']+=1
                else:e['connection']=[]
            elif mode=='duplicate_send':bad.append(deepcopy(next(e for e in bad if e['kind']=='aiohttp_outbound')))
            else:bad=[e for e in bad if e['kind'] in ('observer_installed','sdk_prepared')]
            assert not evaluate_events(bad,cutoff_unix_time=cutoff)['observability_contract_passed'],mode
            negatives.append(mode)
        observer.uninstall()
        assert ClientRequest.send is original_send and BaseConnector._release is original_release and ResponseHandler.connection_lost is original_lost
    assert openai.AsyncOpenAI._build_request is original_methods[0]
    assert before=={str(p.relative_to(ROOT)):sha(p) for p in protected}, 'protected source changed'
    assert not ATTEMPTS and not PRIVATE, (ATTEMPTS,len(PRIVATE))
    raw=(directory/'UPSTREAM_CONNECTION_EVENTS.jsonl').read_text()
    assert FAKE_KEY not in raw and 'Authorization' not in raw and 'A'*100 not in raw
    report={'schema':'recovery05-post-observer-offline-v1','passed':True,'real_model_requests':0,'real_network_requests':0,'socket_or_subprocess_attempts':0,'private_or_env_reads':0,'Darwin_useragent_platform_metadata_stubbed_to_avoid_uname_file_subprocesses':True,'default_import_no_patch':True,'native_config_aliases':6,'real_Router_SDK_HTTPX_builds':2,'real_native_aiohttp_forwarder_fake_session_calls':2,'synthetic_aiohttp_send_passthrough_methods':passthrough,'recorded_sdk_methods':['POST','POST'],'recorded_aiohttp_methods':['POST','POST'],'two_call_cap_rejected':cap,'nonPOST_wrongtarget_othermodel_ignored':True,'wrappers_uninstalled_exactly':True,'old_parent_evaluator_compatible':legacy['observability_contract_passed'],'method_aware_v2_evaluator_passed':good['observability_contract_passed'],'negative_controls':negatives,'wire_cases':captures,'source_sha256':{'scripts/gpt52_probe_connection_observer_v2.py':sha(ROOT/'scripts/gpt52_probe_connection_observer_v2.py'),'scripts/gpt52_recovery05_probe_profiles.py':sha(ROOT/'scripts/gpt52_recovery05_probe_profiles.py'),'tests/check_gpt52_recovery05_observer.py':sha(__file__)},'protected_original_sources_sha256':before,'actual_connection_closure_proven':False,'long_wait_fix_or_root_cause_proven':False,'real_probe_or_formal_approved':False}
    p=OUT/'OFFLINE_SELF_CHECK.json';p.write_text(json.dumps(report,indent=2)+'\n');p.chmod(0o600)
    print(json.dumps({'passed':True,'wire_bytes':[c['body_bytes'] for c in captures],'recorded_POSTs':2,'negative_controls':len(negatives),'model_or_network_calls':0}))

if __name__=='__main__':asyncio.run(main())
