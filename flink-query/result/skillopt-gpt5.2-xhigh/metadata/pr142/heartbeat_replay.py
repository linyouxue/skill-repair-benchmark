"""No provider requests. Offline streaming replay through HTTPX MockTransport."""
from pathlib import Path
import tempfile,sys,json,asyncio,hashlib,importlib.util,httpx
b=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(b/'heartbeat'))
import native_responses_post as new
import native_responses_call_bundle as gate
spec=importlib.util.spec_from_file_location('old_post',b.parents[1]/'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/native-responses-owned-retry-lifecycle-candidate/native_responses_post.py')
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
root=b.parents[1]/'.local/native-responses-formal-vault/flink-nativev2-20270101/runs/flink-query/scale/run_01_attempt_05'
failed=next(root.glob('*/transport/1155*/upstream-decoded.sse'))
def sha(x):return hashlib.sha256(x).hexdigest()
async def play(module,source,sse,expect):
    body=json.loads((source.parent/'original-normalized-body.json').read_bytes())
    async def simulate(request):
        return httpx.Response(200,headers={'content-type':'text/event-stream'},content=sse)
    with tempfile.TemporaryDirectory(dir=b/'offline') as tmp:
        async with httpx.AsyncClient(transport=httpx.MockTransport(simulate),trust_env=False) as client:
            async def post(handler,url,*,json,stream=False,timeout=3600):
                return await client.send(client.build_request('POST',url,json=json),stream=stream)
            fn=module.make_wrapper(post,evidence_root=tmp,enabled=True)
            try: response=await fn(None,module.ENDPOINT,json=body,timeout=3600)
            except module.StreamError as e:
                assert expect==str(e),(expect,str(e))
                return
            assert not expect and response.json()==json.loads((source.parent/'terminal-response.json').read_bytes())
            assert gate._sse_terminal(sse)[0]==response.json()
            assert next(Path(tmp).glob('*/upstream-decoded.sse')).read_bytes()==sse
async def main():
    raw=failed.read_bytes()
    await play(old,failed,raw,'unknown_event_type')
    await play(new,failed,raw,'missing_terminal')
    try:gate._sse_terminal(raw)
    except gate.BundleValidationError as e:assert str(e)=='SSE_terminal_missing'
    else:raise AssertionError
    frames=[k for k in raw.split(b'\n\n') if k.startswith(b'event: keepalive')]
    assert len(frames)==7
    status=[]
    for terminal in sorted(root.glob('*/transport/*/terminal-response.json')):
        source=terminal.parent/'upstream-decoded.sse'
        data=source.read_bytes()
        await play(new,source,data,None)
        pos=data.index(b'event: response.completed')
        joined=data[:pos]+b'\n\n'.join(frames)+b'\n\n'+data[pos:]
        await play(new,source,joined,None)
        status.append(sha(data))
    assert len(status)==9
    for extra,why in [(b'event: keepalive\ndata: {"type":"keepalive","sequence_number":true}\n\n','invalid_keepalive'),
                      (b'event: keepalive\ndata: {"type":"keepalive","sequence_number":5,"error":{}}\n\n','invalid_keepalive'),
                      (b'event: other\ndata: {"type":"other"}\n\n','unknown_event_type')]:
        await play(new,source,data[:pos]+extra+data[pos:],why)
    await play(new,source,data+frames[0]+b'\n\n','event_after_terminal')
    report=dict(passed=True,failed_partial_sha256=sha(raw),unmodified_completed_streams=status,each_tested_with_7_extra_heartbeats=True,
      old_failure='unknown_event_type',new_partial_failure='missing_terminal',negative_controls=4,
      network_calls=0,via='HTTPX MockTransport',files={p.name:sha(p.read_bytes()) for p in (b/'heartbeat').glob('*.py')})
    print(report)
    (b/'offline/HEARTBEAT_REPLAY.json').write_text(json.dumps(report,indent=2))
asyncio.run(main())
