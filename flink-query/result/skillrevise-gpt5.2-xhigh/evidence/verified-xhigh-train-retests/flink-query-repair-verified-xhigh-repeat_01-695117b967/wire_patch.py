
import httpx,json,hashlib,datetime,os
_host='maas.tatucloud.com'
_log=__import__('pathlib').Path(__file__).with_name('xhigh_wire.jsonl')
def _force(request):
    if request.url.host!=_host or request.method!='POST' or not request.url.path.endswith(('/responses','/chat/completions')):
        return request
    body=json.loads(request.content)
    if not str(body.get('model','')).startswith('gpt-5.2'):
        raise RuntimeError('Unexpected model on xhigh-only route')
    if request.url.path.endswith('/responses'):
        body['reasoning']={**(body.get('reasoning') or {}),'effort':'xhigh'}
        body.pop('reasoning_effort',None)
        field='reasoning.effort'
    else:
        body['reasoning_effort']='xhigh'
        field='reasoning_effort'
    content=json.dumps(body,separators=(',',':')).encode()
    headers={k:v for k,v in request.headers.items() if k.lower() not in ('content-length','transfer-encoding')}
    replacement=httpx.Request(request.method,request.url,headers=headers,content=content,extensions=request.extensions)
    with _log.open('a') as f:
        f.write(json.dumps({'timestamp':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'host':_host,'path':request.url.path,'model':body['model'],'effort_field':field,
            'reasoning_effort':'xhigh','request_sha256':hashlib.sha256(content).hexdigest()})+'\n')
    return replacement
_sync=httpx.Client.send
_async=httpx.AsyncClient.send
def _s(self,request,*a,**kw):return _sync(self,_force(request),*a,**kw)
async def _a(self,request,*a,**kw):return await _async(self,_force(request),*a,**kw)
httpx.Client.send=_s
httpx.AsyncClient.send=_a
