"""Frozen training-split retests, enforcing and recording xhigh at HTTP boundary."""
import hashlib,json,os,shlex,shutil,subprocess,sys,uuid
from pathlib import Path
from urllib.parse import urlparse
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts import repeat_generalization_gpt52 as prior
from scripts import generalization_gpt52 as base
SOURCE=prior.SOURCE
OUT=ROOT/'runs/pr130-frozen-train-xhigh-20261220'
TASKS={'flink-query':'repair','reserves-at-risk-calc':'train'}

def wire_patch(destination):
    from benchflow.providers import litellm_runtime as runtime
    host=urlparse(os.environ['BENCHFLOW_PROVIDER_BASE_URL']).hostname
    if not host:raise RuntimeError('No upstream hostname')
    proxy=os.environ.get('PR130_UPSTREAM_PROXY','')
    if proxy and proxy not in ('http://host.docker.internal:18743','http://host.docker.internal:18744'):
        raise RuntimeError('Unexpected PR130 fixed-destination relay')
    # Process-local runtime hook only: other concurrently running experiments are unchanged.
    source=r"""
import httpx,json,hashlib,datetime,os
_host=HOST
_proxy=PROXY
_excluded=[x.strip() for x in (os.environ.get('NO_PROXY','')+','+os.environ.get('no_proxy','')).split(',') if x.strip()]
if _proxy:
    for k in ('HTTPS_PROXY','https_proxy'):
        os.environ[k]=_proxy
    _excluded=[x for x in _excluded if x!='*' and not _host.endswith(x.lstrip('.'))]
    _excluded.extend(['localhost','127.0.0.1','host.docker.internal'])
else:
    _excluded.append(_host)
_no_proxy=','.join(dict.fromkeys(_excluded))
os.environ['NO_PROXY']=_no_proxy
os.environ['no_proxy']=_no_proxy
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
            'reasoning_effort':'xhigh','transport':'fixed_destination_connect_relay' if _proxy else 'direct',
            'request_sha256':hashlib.sha256(content).hexdigest()})+'\n')
    return replacement
_sync=httpx.Client.send
_async=httpx.AsyncClient.send
def _s(self,request,*a,**kw):return _sync(self,_force(request),*a,**kw)
async def _a(self,request,*a,**kw):return await _async(self,_force(request),*a,**kw)
httpx.Client.send=_s
httpx.AsyncClient.send=_a
""".replace('HOST',repr(host)).replace('PROXY',repr(proxy),1)
    upload=runtime._upload_text
    async def wrapped(sandbox,text,target_path,suffix):
        if target_path.endswith('/sitecustomize.py'):
            text=text+'\n'+source
        return await upload(sandbox,text,target_path,suffix)
    runtime._upload_text=wrapped
    stop=runtime.SandboxLiteLLMProcess.stop
    async def capture(self):
        try:
            result=await self.sandbox.exec('cat '+shlex.quote(self.runtime_dir+'/xhigh_wire.jsonl'),timeout_sec=15)
            if result.return_code==0 and (result.stdout or '').strip():
                with (destination/'upstream_effort.jsonl').open('a') as f:f.write(result.stdout.rstrip()+'\n')
        finally:await stop(self)
    runtime.SandboxLiteLLMProcess.stop=capture
    (destination/'wire_patch.py').write_text(source)

def prepare(task,split):
    source=SOURCE/task/split
    home=OUT/'prepared'/task/split
    expected=dict(base.read(source/'prepared.json')['task_hashes'])
    transport=source/'download_transport_recovery.json'
    if transport.exists():
        for name,row in base.read(transport)['changes'].items():
            expected['environment/'+name]=row['hardened_sha256']
    assert base.hashes(source/'tasks'/task)==expected
    if not home.exists():
        home.mkdir(parents=True)
        shutil.copytree(source/'tasks',home/'tasks')
        shutil.copy2(source/'manifest.json',home/'manifest.json')
        shutil.copy2(source/'images.json',home/'images.json')
    assert base.hashes(home/'tasks'/task)==expected
    if task=='flink-query':
        record=base.read(home/'images.json')['tasks'][task]
        if subprocess.run(['docker','image','inspect',record['image']],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:
            from benchflow._utils.task_authoring import task_digest
            env=home/'tasks'/task/'environment'
            cache=prior.OUTPUT/'flink-cache';name='flink-1.20.3-bin-scala_2.12.tgz'
            recipe=(env/'Dockerfile').read_text()
            digest=hashlib.file_digest((cache/name).open('rb'),'sha512').hexdigest()
            fetch='RUN wget -q --tries=3 "${FLINK_DIST_URL}" -O '+name+' && '
            assert recipe.count(fetch)==1 and digest+'  '+name in recipe
            recipe=recipe.replace(fetch,'COPY --from=distcache /'+name+' /'+name+'\nRUN ')
            # Reuse only the Maven dependencies of an already verified image.
            # Never copy the held-out workspace or data into training.
            scale=prior.OUTPUT/'prepared/flink-query/scale/tasks/flink-query/environment'
            for relative in ('workspace/pom.xml','prepare_maven.py'):
                assert (env/relative).read_bytes()==(scale/relative).read_bytes(), relative
            cache_image='skillrevise-flink-repeats:scale'
            cache_id=subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',cache_image],text=True).strip()
            start=recipe.index('RUN MAVEN_REPOSITORY_URL=')
            end=recipe.index('\n\nCOPY workspace /app/workspace',start)
            recipe=recipe[:start]+(
                'COPY --from='+cache_image+' /root/.m2 /root/.m2\n'
                'COPY --from='+cache_image+' /etc/skel/.m2 /etc/skel/.m2\n'
                'COPY --from='+cache_image+' /etc/maven/settings.xml /etc/maven/settings.xml\n'
                'RUN mvn -o --batch-mode --no-transfer-progress -f /tmp/flink-maven/pom.xml clean package -q && rm -rf /tmp/flink-maven /tmp/prepare_maven.py'
            )+recipe[end:]
            tag='skillrevise-flink-repeats:repair'
            subprocess.run(['docker','build','--build-context','distcache='+str(cache),'-t',tag,'-f','-',str(env)],input=recipe,text=True,check=True)
            identity=subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',tag],text=True).strip()
            base.write(home/'images.json',{'schema_version':1,'tasks':{task:{'image':tag,'image_id':identity,'task_digest':task_digest(home/'tasks'/task)}}})
            base.write(home/'download_recovery.json',{'sha512':digest,'recipe':recipe,
                'maven_cache_image_id':cache_id,'same_pom_and_preparer':True,'heldout_workspace_copied':False})
    base.build_images(home)
    return home

def worker(task,repeat):
    split=TASKS[task];dest=OUT/task/split/repeat
    if (dest/'evaluation.json').exists():return
    if dest.exists():raise RuntimeError('Incomplete trial retained '+str(dest))
    prior.check_code()
    frozen=SOURCE/task/'frozen_skills'
    expected=base.read(SOURCE/task/'freeze.json')['bundle_hashes']
    assert base.hashes(frozen)==expected
    home=prepare(task,split)
    dest.mkdir(parents=True)
    base.RUN=dest
    prior.isolation.install_request_recovery()
    prior.install_gateway_effort('xhigh')
    wire_patch(dest)
    from skillrevise.benchmarks.unified_executor_adapter import build_shared_executor
    from scripts.replay_final_bundles_for_vfr import _result_dict
    executor=build_shared_executor(tasks_root=home/'tasks',jobs_root=dest/'jobs',model='vllm/gpt-5.2',
        reasoning_effort=None,verifier_proxy_mode='off',text_only_retry_limit=1,prebuilt_images_manifest=home/'images.json')
    rid=f'{task}-{split}-verified-xhigh-{repeat}-{uuid.uuid4().hex[:10]}'
    result=executor.run(task_id=task,method_id='skillrevise-pr130-frozen-train-xhigh',stage='frozen-'+split,
                        rollout_id=rid,condition='method-skill',skill_bundle=frozen)
    payload=_result_dict(result)
    raw=Path(payload['result_json']).parent
    wire=dest/'upstream_effort.jsonl'
    sent=[json.loads(x) for x in wire.read_text().splitlines()] if wire.exists() else []
    echoes=[]
    for line in (raw/'trajectory/llm_trajectory.jsonl').read_text().splitlines():
        v=(json.loads(line).get('response',{}).get('body') or {}).get('reasoning')
        if isinstance(v,dict) and v.get('effort'):echoes.append(v['effort'])
    evidence={'rollout_id':rid,'frozen_bundle_hashes':expected,'wire_count':len(sent),
              'response_effort_counts':{x:echoes.count(x) for x in set(echoes)},
              'result':payload,'task':task,'split':split,'repeat':repeat}
    base.write(dest/'attempt.json',evidence)
    valid=(result.execution_ok and result.reward is not None and result.protocol_evidence_valid and result.trajectory_complete
           and result.iteration_accounting_complete and result.skill_exposure.verified and sent and
           all(x['reasoning_effort']=='xhigh' for x in sent) and echoes and set(echoes)=={'xhigh'})
    if not valid:raise RuntimeError('Trial failed validity or xhigh proof gate; do not run remaining slots')
    assert base.hashes(frozen)==expected
    base.write(dest/'evaluation.json',evidence)
    print('VALID VERIFIED XHIGH',task,split,repeat,result.reward,flush=True)

if __name__=='__main__':
    if len(sys.argv)>1:worker(sys.argv[1],sys.argv[2])
    else:
        import fcntl
        OUT.mkdir(parents=True,exist_ok=True)
        with (OUT/'run.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            for repeat in ('repeat_01','repeat_02','repeat_03'):
                for task in TASKS:
                    print('START',task,repeat,flush=True)
                    subprocess.run([sys.executable,__file__,task,repeat],check=True)
            print('DONE six verified training repeats',flush=True)
