"""Opt-in offline candidate for one exact Responses HTTPHandler.post seam.

Import/factory do not load native libraries, inspect env, write or install.
Only the final normalized body's stream flag is changed. No delta aggregation,
background mode, usage estimates, retry or production installation is provided.
"""
import asyncio
from contextvars import ContextVar
from copy import deepcopy
import hashlib
import inspect
import json
import os
from pathlib import Path
import re
import stat
import time
from typing import get_args
from urllib.parse import urlsplit
import uuid

ENDPOINT='https://maas.tatucloud.com/deployer/AIHUBMIX-default/v1/responses'
TOOLS_SHA='45cff1e7c6364a5512c9a3ae0878a90251c11abfef4b7178795fa8d148b43e09'
COLLECTION_SECONDS=3600
CLOSE_SECONDS=10
_context=ContextVar('native_responses_post_candidate',default=None)
_send_owner=None

class ScopeError(RuntimeError):pass
class StreamError(RuntimeError):pass

def _require(value,reason):
    if not value:raise StreamError(reason)

def _encoded(obj):return json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode()
def _sha(raw):return hashlib.sha256(raw).hexdigest()

def _admit(body):
    _require(type(body) is dict,'body_dict_required')
    allowed={'model','input','instructions','tools','tool_choice','reasoning','temperature','store','stream','include','prompt_cache_key','prompt_cache_retention'}
    _require(set(body)<=allowed,'unsupported_final_body_field')
    _require(body.get('model')=='gpt-5.2' and body.get('reasoning')=={'effort':'xhigh'},'fixed_model_effort')
    _require(type(body.get('temperature')) is float and body['temperature']==1.0,'fixed_temperature')
    _require(body.get('store') is False and ('stream' not in body or body['stream'] is False),'literal_false_store_optional_nonstream')
    _require(('prompt_cache_key' in body)==('prompt_cache_retention' in body),'cache_pair_required')
    if 'prompt_cache_key' in body:
        _require(type(body['prompt_cache_key']) is str,'cache_key_string')
        _require(type(body['prompt_cache_retention']) is str and body['prompt_cache_retention']=='24h','cache_retention_24h')
    _require(body.get('tool_choice')=='auto','source_tool_choice')
    _require('include' not in body or body['include'] in ([],['reasoning.encrypted_content']),'existing_include_only')
    _require('instructions' not in body or isinstance(body['instructions'],str),'instructions_text')
    tools=body.get('tools')
    _require(type(tools) is list and len(tools)==6,'six_function_schemas')
    _require(_sha(json.dumps(tools,sort_keys=True,separators=(',',':')).encode())==TOOLS_SHA,'exact_tools_schema')
    _require(type(body.get('input')) is list and bool(body['input']),'full_input_required')
    def walk(v):
        if isinstance(v,dict):
            _require(not any(k in v for k in ('cache_control','namespace')),'unsupported_content_marker')
            for w in v.values():walk(w)
        elif isinstance(v,list):
            for w in v:walk(w)
    walk(body)

def _private_directory(root):
    root=Path(root).absolute()
    for p in (root,*root.parents):
        if p.exists() or p.is_symlink():
            s=p.lstat()
            _require(not stat.S_ISLNK(s.st_mode) and stat.S_ISDIR(s.st_mode),'unsafe_private_ancestor')
            if s.st_uid==os.geteuid():_require(not s.st_mode&0o022,'writable_private_ancestor')
    root.mkdir(mode=0o700,parents=False,exist_ok=True)
    s=root.stat();_require(s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700,'private_root_must_0700')
    out=root/uuid.uuid4().hex;out.mkdir(mode=0o700)
    return out

def _write(path,raw):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb')as f:f.write(raw)

def _usage(response):
    u=response.get('usage');_require(type(u) is dict,'missing_usage')
    vals=[u.get(k)for k in ('input_tokens','output_tokens','total_tokens')]
    _require(all(type(v) is int and v>=0 for v in vals) and vals[2]>0 and vals[0]+vals[1]==vals[2],'invalid_usage')

def _mime(response):
    value=response.headers.get('content-type','').split(';',1)[0].strip().lower()
    return 'event-stream' if value=='text/event-stream' else ('json' if value=='application/json' else ('other' if value else 'missing'))

def make_wrapper(original,*,evidence_root=None,enabled=False):
    """Return an uninstalled wrapper. A future reviewed owner must install it."""
    async def wrapped(handler,url,*args,**kwargs):
        global _send_owner
        if enabled is not True:return await original(handler,url,*args,**kwargs)
        parsed=urlsplit(str(url))
        if str(url)!=ENDPOINT:
            if parsed.hostname=='maas.tatucloud.com' and parsed.path.endswith('/responses'):
                raise ScopeError('near_target_endpoint_rejected')
            return await original(handler,url,*args,**kwargs)
        bound=inspect.signature(original).bind(handler,url,*args,**kwargs)
        values=bound.arguments
        _require(all(values.get(k) is None for k in ('data','content','files','params')),'json_only_request')
        _require(values.get('stream',False) is False,'frontend_nonstream_required')
        body=values.get('json');_admit(body)
        timeout=values.get('timeout')
        if timeout is None:timeout=getattr(handler,'timeout',None)
        limits=[getattr(timeout,k,None)for k in ('connect','read','write','pool')]
        _require((type(timeout) in (int,float) and timeout==3600) or limits==[3600]*4,'original_timeout3600_required')
        # Lazy native imports: disabled/import paths are stdlib-only and do no I/O.
        import httpx
        from openai._streaming import SSEDecoder
        from openai.types.responses import ResponseStreamEvent
        event_types={get_args(t.model_fields['type'].annotation)[0]
                     for t in get_args(get_args(ResponseStreamEvent)[0])}
        out=_private_directory(evidence_root)
        start=time.monotonic();receipts=[];files={};response=None;terminal=None;identity=None;done=False
        state={'pid':os.getpid(),'request_id':out.name,'httpx_send_entry_count':0,'event_count':0,
               'upstream_status_code':None,'mime_class':None,'response_closed':False,
               'complete':False,'failure_classes':[],'terminal_status':None,
               'normalized_stream_field_present':'stream' in body,
               'nonstream_semantics':'explicit_false' if 'stream' in body else 'native_absent_default',
               'send_entry_is_not_remote_receipt_or_TCP_byte_proof':True}
        expected=deepcopy(body);expected['stream']=True
        def save(name,raw):_write(out/name,raw);files[name]=_sha(raw)
        def receipt(kind,**safe):receipts.append({'stage':kind,'seconds':time.monotonic()-start,**safe})
        save('original-normalized-body.json',_encoded(body))
        bound.arguments['json']=expected;bound.arguments['stream']=True
        error=None;owner=None;token=None;last_response=[]
        initial_client=getattr(handler,'client',None);deferred_clients=[];first_recovery_error=None
        state['native_send_errors']=[];state['owned_recovery_clients']=[]
        original_send=httpx.AsyncClient.send
        def own_recovery_client(client,ordinal):
            # The pinned native post creates this client, not the adapter. Only
            # its local recovery finally-close is deferred; main client stays owned.
            _require(ordinal==2 and first_recovery_error is not None and client is not initial_client and not deferred_clients,'unproven_recovery_client')
            _require(not client.is_closed,'recovery_client_already_closed')
            original_close=client.aclose;had_own='aclose' in vars(client);old_own=vars(client).get('aclose')
            facts={'ordinal':ordinal,'first_error_class':first_recovery_error,'native_close_requests':0,'actual_close_attempts':0,'actual_close_completed':False,'close_hook_restored':False}
            async def defer_close():
                _require(_context.get() is state,'recovery_close_foreign_context')
                facts['native_close_requests']+=1
                receipt('native_recovery_close_deferred',ordinal=ordinal)
            client.aclose=defer_close
            deferred_clients.append((client,original_close,defer_close,had_own,old_own,facts))
            state['owned_recovery_clients'].append(facts)
            receipt('native_recovery_client_owned',ordinal=ordinal)
        async def observe_send(client,request,*a,**kw):
            nonlocal first_recovery_error
            if _context.get() is not state:return await original_send(client,request,*a,**kw)
            state['httpx_send_entry_count']+=1;n=state['httpx_send_entry_count']
            save('actual-prepared-body-%03d.json'%n,request.content)
            actual=json.loads(request.content)
            _require(request.method=='POST' and str(request.url)==ENDPOINT,'prepared_request_endpoint')
            _require(actual==expected,'prepared_body_not_only_stream_diff')
            receipt('httpx_send_entered',ordinal=n,body_sha256=_sha(request.content),bytes=len(request.content))
            if n==2 and first_recovery_error is not None:own_recovery_client(client,n)
            try:result=await original_send(client,request,*a,**kw)
            except BaseException as exc:
                state['native_send_errors'].append({'ordinal':n,'error_class':type(exc).__name__})
                receipt('httpx_send_failed',ordinal=n,error_class=type(exc).__name__)
                if n==1 and isinstance(exc,(httpx.ConnectError,httpx.RemoteProtocolError)):first_recovery_error=type(exc).__name__
                raise
            last_response[:]=[result]
            return result
        try:
            _require(_send_owner is None,'concurrent_or_foreign_observer')
            owner=observe_send;_send_owner=owner;httpx.AsyncClient.send=owner
            token=_context.set(state)
            async with asyncio.timeout(COLLECTION_SECONDS):
                response=await original(*bound.args,**bound.kwargs)
                _require(isinstance(response,httpx.Response),'HTTPX_response_required')
                state['upstream_status_code']=response.status_code;state['mime_class']=_mime(response)
                receipt('headers',status=response.status_code,mime_class=state['mime_class'])
                _require(not response.history,'redirected_response_rejected')
                _require(response.request.method=='POST' and str(response.request.url)==ENDPOINT,'response_request_identity')
                _require(json.loads(response.request.content)==expected,'response_request_body_mismatch')
                if response.status_code!=200 or state['mime_class']!='event-stream':
                    save('upstream-error-body.decoded',await response.aread())
                    raise StreamError('upstream_status_or_MIME')
                rawpath=out/'upstream-decoded.sse'
                fd=os.open(rawpath,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                with os.fdopen(fd,'wb')as raw:
                    async def bytes_stream():
                        async for chunk in response.aiter_bytes():
                            raw.write(chunk);raw.flush();receipt('decoded_chunk',bytes=len(chunk))
                            yield chunk
                    decoder=SSEDecoder()
                    async for event in decoder.aiter_bytes(bytes_stream()):
                        if event.data=='[DONE]':
                            _require(terminal is not None and not done,'invalid_DONE');done=True;continue
                        payload=event.json();_require(type(payload) is dict,'event_object')
                        kind=payload.get('type');_require(isinstance(kind,str),'event_type')
                        if kind=='keepalive':
                            _require(event.event=='keepalive' and identity is not None
                                     and set(payload)=={'type','sequence_number'}
                                     and type(payload['sequence_number']) is int
                                     and payload['sequence_number']>=0,'invalid_keepalive')
                        else:
                            _require(kind in event_types,'unknown_event_type')
                        _require(event.event in (None,kind),'event_type_mismatch')
                        _require(terminal is None,'event_after_terminal')
                        state['event_count']+=1;receipt('SSE_event',event_type=kind)
                        _require(kind not in ('error','response.error','response.failed') and payload.get('error') is None,'provider_error_event')
                        snap=payload.get('response')
                        _require(not isinstance(snap,dict) or (snap.get('error') is None and snap.get('status')!='failed'),'provider_error_response')
                        rid=snap.get('id')if isinstance(snap,dict)else payload.get('response_id')
                        if rid is not None:
                            _require(isinstance(rid,str) and bool(rid),'invalid_response_id')
                            if identity is None:identity=rid
                            _require(rid==identity,'response_identity_changed')
                        if kind in ('response.completed','response.incomplete'):
                            _require(type(snap) is dict and snap.get('object')=='response','terminal_full_response')
                            _require(isinstance(snap.get('id'),str) and bool(snap['id']) and snap['id']==identity,'terminal_response_id')
                            status='completed' if kind=='response.completed' else 'incomplete'
                            _require(snap.get('status')==status and snap.get('error') is None,'terminal_status_error')
                            _require(bool(re.fullmatch(r'gpt-5\.2(?:-\d{4}-\d{2}-\d{2})?',str(snap.get('model')))),'terminal_model')
                            _require(type(snap.get('output')) is list,'terminal_output_list');_usage(snap)
                            details=snap.get('incomplete_details')
                            _require((status=='completed' and details is None) or
                                     (status=='incomplete' and type(details) is dict and details.get('reason') in ('max_output_tokens','content_filter')),'terminal_incomplete_details')
                            terminal=snap;state['terminal_status']=status
                            save('terminal-response.json',_encoded(snap))
                files['upstream-decoded.sse']=_sha(rawpath.read_bytes())
                _require(terminal is not None,'missing_terminal')
                # Decoder ignores an EOF line without a terminating blank block.
                rawbytes=rawpath.read_bytes()
                _require(rawbytes.endswith((b'\n\n',b'\r\n\r\n',b'\r\r')),'truncated_SSE_frame')
                _require(state['httpx_send_entry_count']==1,'multiple_native_send_entries')
                state['complete']=True
        except BaseException as exc:
            error=exc;state['complete']=False;state['failure_classes'].append(type(exc).__name__)
        finally:
            close_deadline=time.monotonic()+CLOSE_SECONDS if deferred_clients else None
            if response is None and last_response:response=last_response[0]
            if response is not None:
                state['upstream_status_code']=response.status_code;state['mime_class']=_mime(response)
                if error is not None and not (out/'upstream-decoded.sse').exists() and 'upstream-error-body.decoded' not in files:
                    try:save('upstream-error-body.decoded',response.content)
                    except Exception as unavailable:state['error_body_unavailable_class']=type(unavailable).__name__
                try:
                    await asyncio.wait_for(response.aclose(),CLOSE_SECONDS if close_deadline is None else max(1e-9,close_deadline-time.monotonic()))
                    state['response_closed']=response.is_closed
                    _require(response.is_closed,'close_not_confirmed')
                except BaseException as exc:
                    state['complete']=False;state['failure_classes'].append(type(exc).__name__)
                    if error is None:error=exc
            for client,original_close,defer_close,had_own,old_own,facts in reversed(deferred_clients):
                owned=vars(client).get('aclose') is defer_close
                if not owned:
                    state['complete']=False;state['failure_classes'].append('RecoveryClientOwnershipError')
                    if error is None:error=StreamError('recovery_client_close_owner_changed')
                try:
                    facts['actual_close_attempts']+=1;receipt('native_recovery_actual_close_entered',ordinal=facts['ordinal'])
                    await asyncio.wait_for(original_close(),max(1e-9,close_deadline-time.monotonic()))
                    _require(client.is_closed,'recovery_client_close_not_confirmed')
                    facts['actual_close_completed']=True
                    receipt('native_recovery_actual_close_completed',ordinal=facts['ordinal'])
                    _require(facts['native_close_requests']==1,'native_recovery_close_count')
                except BaseException as exc:
                    state['complete']=False;state['failure_classes'].append(type(exc).__name__);facts['close_error_class']=type(exc).__name__
                    if error is None:error=exc
                finally:
                    try:
                        if vars(client).get('aclose') is defer_close:
                            if had_own:client.aclose=old_own
                            else:delattr(client,'aclose')
                            facts['close_hook_restored']=True
                    except BaseException as exc:
                        state['complete']=False;state['failure_classes'].append(type(exc).__name__);facts['restore_error_class']=type(exc).__name__
                        if error is None:error=exc
            if token is not None:_context.reset(token)
            if owner is not None:
                if httpx.AsyncClient.send is owner:httpx.AsyncClient.send=original_send
                else:
                    state['complete']=False;state['failure_classes'].append('ObserverOwnershipError')
                    if error is None:error=StreamError('send_observer_ownership_changed')
                _send_owner=None
            receipt('finished',response_closed=state['response_closed'])
            def late_write_failure(exc):
                nonlocal error
                state['complete']=False;state['failure_classes'].append(type(exc).__name__)
                state.setdefault('late_write_error_classes',[]).append(type(exc).__name__)
                if error is None:error=exc
            try:save('monotonic-receipts.json',_encoded(receipts))
            except BaseException as exc:late_write_failure(exc)
            # Include partial raw files even when parsing/read failed.
            try:
                if (out/'upstream-decoded.sse').exists():files['upstream-decoded.sse']=_sha((out/'upstream-decoded.sse').read_bytes())
            except BaseException as exc:late_write_failure(exc)
            try:state['source_sha256']=_sha(Path(__file__).read_bytes())
            except BaseException as exc:late_write_failure(exc)
            state.update(schema='native-responses-post-candidate-v1',files_sha256=files,
                         collection_seconds=COLLECTION_SECONDS,close_seconds=CLOSE_SECONDS,
                         raw_local_only=True,
                         actual_ASGI_frontend_or_callback_binding_proven=False,publication_approved=False)
            try:_write(out/'TRANSPORT.json',_encoded(state))
            except BaseException as exc:late_write_failure(exc)
        if error is not None:
            try:
                setattr(error,'skillopt_native_responses_capture_id',out.name)
                if state.get('late_write_error_classes'):
                    setattr(error,'skillopt_native_responses_late_write_error_classes',tuple(state['late_write_error_classes']))
            except Exception:pass
            raise error
        _require(state['complete'] and state['response_closed'],'not_complete_closed')
        return httpx.Response(200,request=response.request,headers={'content-type':'application/json'},json=terminal,
            extensions={'skillopt_native_responses_capture_id':out.name,
                        'skillopt_native_responses_terminal_status':state['terminal_status']})
    return wrapped
