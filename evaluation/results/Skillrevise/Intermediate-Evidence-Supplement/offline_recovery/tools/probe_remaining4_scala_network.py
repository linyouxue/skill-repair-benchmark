"""No paid inference: test provider connectivity in the pinned Scala runtime image."""
import json,os,subprocess,time
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments');O=D/'runs/remaining26-reexecution-20261216-r1'
plan=next(r for r in json.loads((O/'private_plan.json').read_text()) if r['run'].endswith('58863226efaa'))
image=plan['route']['image_id'];output=O/'scala_network_probe_20261217.json'
script=r'''import asyncio,json,os,socket,ssl,time,urllib.parse
import aiohttp
url=os.environ.get('OPENAI_BASE_URL') or os.environ.get('BENCHFLOW_PROVIDER_BASE_URL') or 'https://maas.tatucloud.com/v1'
host=urllib.parse.urlparse(url).hostname;port=443
out=dict(host=host,uid=os.getuid(),proxy_variable_presence={k:bool(os.environ.get(k)) for k in ['HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','NO_PROXY','http_proxy','https_proxy','all_proxy','no_proxy']},checks=[])
try:out['resolved_addresses']=sorted({i[4][0] for i in socket.getaddrinfo(host,port,type=socket.SOCK_STREAM)})
except Exception as e:out['dns_error']=str(e)
async def main():
 for trust in [False,True]:
  for family in [socket.AF_UNSPEC,socket.AF_INET]:
   start=time.monotonic();r=dict(trust_env=trust,family=family)
   try:
    async with aiohttp.ClientSession(trust_env=trust,connector=aiohttp.TCPConnector(family=family),timeout=aiohttp.ClientTimeout(total=20)) as s:
     async with s.get(url.rstrip('/')+'/models') as response:
      r.update(status=response.status,upstream_tls_connected=True)
      await response.read()
   except Exception as e:r.update(error_type=type(e).__name__,error=str(e),upstream_tls_connected=False)
   r['elapsed']=time.monotonic()-start;out['checks'].append(r)
 print(json.dumps(out))
asyncio.run(main())
'''
command=['docker','run','--rm','--pull=never','--network','bridge','--memory','256m','--memory-swap','256m','--cpus','1','-v','benchflow-openhands-runtime-v2-glibc231:/opt/benchflow/openhands-runtime:ro']
for key in ['OPENAI_BASE_URL','BENCHFLOW_PROVIDER_BASE_URL','HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','NO_PROXY','http_proxy','https_proxy','all_proxy','no_proxy']:
 if os.environ.get(key):command+=['-e',key]
command+=['--entrypoint','/opt/benchflow/openhands-runtime/litellm-venv/bin/python',image,'-c',script]
p=subprocess.run(command,capture_output=True,timeout=100)
receipt=dict(time=time.time(),image_id=image,scope='Trusted proxy UID/root in pinned task image and same mounted LiteLLM environment; no agent and no inference or API key',returncode=p.returncode)
if p.returncode==0:receipt['probe']=json.loads(p.stdout)
else:receipt['error']=p.stderr.decode(errors='replace')[-1000:]
output.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt))
