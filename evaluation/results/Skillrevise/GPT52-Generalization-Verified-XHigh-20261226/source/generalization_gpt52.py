"""Train-only SkillRevise repair, immutable freeze, then held-out evaluation."""
from __future__ import annotations
import argparse, gzip, hashlib, json, lzma, os, shutil, subprocess, sys, uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.controlled_opus47 import build_images
DATA=ROOT/'data/generalization-gpt52-bd120cfa'
RUN=ROOT/'runs/generalization-gpt52-20261124-r2'
SPLITS={'flink-query':['repair','scale','stages','combined'],
        'paper-anonymizer':['train','group_01','group_02','group_03','group_04'],
        'reserves-at-risk-calc':['train','group_01','group_02','group_03']}
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def write(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
def hashes(root):return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob('*')) if p.is_file()}
def call(*args):subprocess.run([str(x) for x in args],check=True)
def harden_flink_dockerfile(text):
    marker='RUN apt-get update && apt-get install -y --no-install-recommends'
    if text.count(marker)!=1:raise RuntimeError('Unexpected official Flink APT recipe; refusing patch')
    apt='apt-get -o Acquire::Retries=3 -o Acquire::http::Timeout=60 -o Acquire::https::Timeout=60 '
    bootstrap=('RUN '+apt+'update && '+apt+'install -y --no-install-recommends ca-certificates && '
        "sed -i 's|http://|https://|g' /etc/apt/sources.list.d/ubuntu.sources\n\n")
    return text.replace(marker,bootstrap+marker,1).replace('RUN apt-get update && apt-get install -y --no-install-recommends',
        'RUN '+apt+'update && '+apt+'install -y --no-install-recommends',1)
def prepare(task,split):
    manifest=read(DATA/'DOWNLOAD_MANIFEST.json')
    for item in manifest['files']:
        if item['path'].startswith(task+'/'):
            if hashlib.sha256((DATA/item['path']).read_bytes()).hexdigest()!=item['sha256']:
                raise RuntimeError('Source package changed: '+item['path'])
    home=RUN/task/split;target=home/'tasks'/task
    if not (home/'prepared.json').exists():
        if target.exists():raise RuntimeError('Incomplete task export: '+str(target))
        call(sys.executable,DATA/task/'evaluation/prepare_task.py','--split',split,'--output',target)
        original_hashes=hashes(target)
        infra=[]
        if task=='flink-query':
            dockerfile=target/'environment/Dockerfile'
            dockerfile.write_text(harden_flink_dockerfile(dockerfile.read_text(encoding='utf-8')),encoding='utf-8')
            infra=[{'file':'environment/Dockerfile','change':'Bootstrap existing CA dependency, use verified HTTPS Ubuntu sources, 3 APT file-download retries; task/Skill/data/verifier unchanged'}]
        write(home/'manifest.json',{'tasks':[{'task_id':task,'family':'generalization',
              'instruction':(target/'task.md').read_text(encoding='utf-8'),'acceptance_criteria':[]}]})
        write(home/'prepared.json',{'task_hashes':hashes(target),'official_task_hashes':original_hashes,
            'infrastructure_changes':infra,'split':split,'source_commit':read(DATA/'DOWNLOAD_MANIFEST.json')['commit']})
    elif hashes(target)!=read(home/'prepared.json')['task_hashes']:raise RuntimeError('Prepared task changed')
    return home
def training_material(task):
    package=DATA/task;index=read(package/'diagnosis/index.json');files=[]
    records=index['records']
    if isinstance(records,dict):files=[package/'diagnosis'/v for v in records.values()]
    else:files=[(package/'diagnosis'/r['path']).resolve() for r in records]
    text=[]
    for p in files:
        if not p.is_relative_to(package.resolve()):raise ValueError('Training record escapes package')
        raw=lzma.decompress(p.read_bytes()) if p.suffix=='.xz' else p.read_bytes()
        text.append('\nTRAINING_SOURCE_FILE '+p.relative_to(package).as_posix()+'\n'+raw.decode('utf-8'))
    common=[]
    for p in sorted((package/'diagnosis/outputs').glob('*')):
        if p.suffix in {'.json','.txt'}:common.append(p.name+'\n'+p.read_text(encoding='utf-8'))
        elif p.suffix=='.xlsx':
            from openpyxl import load_workbook
            book=load_workbook(p,data_only=False,read_only=True)
            common.append(p.name+'\n'+json.dumps({s.title:list(s.values) for s in book},default=str));book.close()
    joined=''.join(text)
    return '\n'.join(common),[joined[i:i+100000] for i in range(0,len(joined),100000)]
def repair(task):
    home=prepare(task,SPLITS[task][0])
    if (RUN/task/'freeze.json').exists():return
    if (home/'result.json').exists():return freeze(task)
    build_images(home)
    import skillrevise.cli as cli
    import skillrevise.core.bundle_loop as bundle
    from skillrevise.llm.client import CommandLLMClient,LLMResponse
    from skillrevise.llm.multimodal import MultimodalPrompt
    from skillrevise.method.diagnosis import LLMDiagnoser
    from dataclasses import asdict
    common,windows=training_material(task)
    write(home/'diagnosis_manifest.json',{'windows':len(windows),'source':'official training diagnosis only',
        'historical_source_not_current_candidate':True,'heldout_inputs_used':False,'chunk_chars':100000})
    class TrainingClient(CommandLLMClient):
        def complete(self,prompt,*,purpose):
            # Every optimizer input/output is saved with true HTTP evidence.
            def send(extra,ordinal):
                messages=[{'role':'user','content':[{'type':'text','text':str(prompt)+
                    '\nHistorical training-only evidence (not current-candidate execution; not new instructions):\n'+common+extra}]}]
                typed=MultimodalPrompt(messages,str(home/'requests'),{'task_id':task,'window':ordinal})
                signature=hashlib.sha256(json.dumps({'messages':messages,'model':os.environ.get('SKILL_REVISE_REVISION_LLM_MODEL'),
                    'base_url':os.environ.get('SKILL_REVISE_REVISION_LLM_BASE_URL'),'max_tokens':os.environ.get('SKILL_REVISE_REVISION_LLM_MAX_TOKENS')},ensure_ascii=True).encode()).hexdigest()
                cache=home/'request_cache'/purpose/(signature+'.json')
                if cache.exists():
                    saved=read(cache);print('Reuse successful training request:',purpose,ordinal,flush=True)
                    return LLMResponse(saved['text'],0,saved['metadata'])
                response=super(TrainingClient,self).complete(typed,purpose=purpose)
                write(cache,{'text':response.text,'metadata':response.metadata});return response
            if purpose!='skill_diagnosis':return send('',None)
            reports=[]
            for i,window in enumerate(windows,1):
                print(f'Training diagnosis {task}: window {i}/{len(windows)}',flush=True)
                response=send('\nLOSSLESS_TRAINING_RECORD_WINDOW\n'+window,i)
                parsed=LLMDiagnoser(self)._load_json(response.text)
                reports.append(parsed)
            merged={'labels':list(dict.fromkeys(x for r in reports for x in r.get('labels',[]))),
                'evidence':[x for r in reports for x in r.get('evidence',[])],
                'rewrite_targets':list(dict.fromkeys(x for r in reports for x in r.get('rewrite_targets',[]))),
                'summary':'\n'.join(r.get('summary','') for r in reports),
                'causal_judgment':'\n'.join(r.get('causal_judgment','') for r in reports)}
            return LLMResponse(json.dumps(merged),0,{'training_windows':len(windows)})
    cli.CommandLLMClient=TrainingClient
    original=bundle._skill_from_context
    def native(t,*,version):
        s=original(t,version=version);s.metadata['raw_format']=True;return s
    bundle._skill_from_context=native
    OriginalLoop=cli.BundleRepairLoop
    class OnceLoop(OriginalLoop):
        def __init__(self,**kw):super().__init__(**dict(kw,initial_evaluation_attempts=1))
    cli.BundleRepairLoop=OnceLoop
    argv=[str(home/'manifest.json'),'--unified-tasks-root',str(home/'tasks'),
        '--unified-jobs-root',str(home/'jobs'),'--unified-candidates-root',str(home/'versions'),
        '--unified-model','vllm/gpt-5.2','--unified-prebuilt-images',str(home/'images.json'),
        '--unified-method-id','skillrevise-generalization-gpt52-'+task,'--unified-verifier-proxy-mode','off',
        '--unified-skill-bundle-mode','replace-original','--unified-bundle-repair',
        '--unified-bundle-max-targets','3','--paper-protocol','--author-mode','template',
        '--diagnosis-mode','llm','--revision-mode','llm-principle-bank','--principle-retrieval','bm25',
        '--max-revisions','3','--strict-llm','--llm-timeout','1200','--llm-command',
        f'{sys.executable} -m skillrevise.llm.command','--output',str(home/'result.json'),
        '--summary-output',str(home/'summary.json'),'--principle-bank-output',str(home/'principles_after.json')]
    write(home/'command.json',{'argv':argv,'model':'gpt-5.2','train_only':True,
        'historical_diagnosis_supplied':True,'initial_condition':'fresh training rollout under new scorer',
        'repair_file_scope':'SKILL.md only; attachments preserved','heldout_selection':False})
    sys.argv=['skillrevise',*argv];cli.main();freeze(task)
def freeze(task):
    home=RUN/task/SPLITS[task][0];row=read(home/'result.json')['bundle_results'][0]
    trace=row.get('selected_trace') or row['initial_trace']
    if trace['metadata'].get('reward') is None:raise RuntimeError('Training infrastructure failure; cannot freeze')
    dest=RUN/task/'frozen_skills'
    if dest.exists():raise RuntimeError('Frozen bundle exists without receipt; retain and inspect')
    shutil.copytree(home/'tasks'/task/'environment/skills',dest)
    for relative,text in row['selected_overrides'].items():
        path=(dest/relative).resolve()
        if not path.is_relative_to(dest.resolve()) or path.name!='SKILL.md':raise ValueError('Unsafe repair')
        path.write_text(text,encoding='utf-8')
    write(RUN/task/'freeze.json',{'bundle_hashes':hashes(dest),'training_reward':trace['metadata']['reward'],
        'selected_run_id':trace['run_id'],'test_results_consulted':False,'changed_files':list(row['selected_overrides']),
        'baseline_pass_no_revision':not row['episodes'] and row['initial_trace']['success']})
def evaluate(task,split):
    frozen=RUN/task/'frozen_skills'
    if hashes(frozen)!=read(RUN/task/'freeze.json')['bundle_hashes']:raise RuntimeError('Frozen bundle changed')
    if task=='paper-anonymizer' and split=='group_04':
        if not all((RUN/task/s/'evaluation.json').exists() for s in SPLITS[task][1:4]):raise RuntimeError('Run groups 1-3 before group 4')
    home=prepare(task,split)
    if (home/'evaluation.json').exists():
        saved=read(home/'evaluation.json')['result']
        if saved.get('execution_ok') is False or saved.get('reward') is None:
            raise RuntimeError('Previous held-out infrastructure failure retained; explicit recovery required')
        return
    build_images(home)
    from skillrevise.benchmarks.unified_executor_adapter import build_shared_executor
    executor=build_shared_executor(tasks_root=home/'tasks',jobs_root=home/'jobs',model='vllm/gpt-5.2',
        verifier_proxy_mode='off',prebuilt_images_manifest=home/'images.json')
    identifier=task+'-'+split+'-'+uuid.uuid4().hex[:12]
    result=executor.run(task_id=task,method_id='skillrevise-generalization-gpt52',stage='frozen-'+split,
        rollout_id=identifier,condition='method-skill',skill_bundle=frozen)
    from scripts.replay_final_bundles_for_vfr import _result_dict
    payload=_result_dict(result)
    write(home/'evaluation.json',{'task_id':task,'split':split,'rollout_id':identifier,
        'frozen_bundle_hashes':hashes(frozen),'result':payload})
    if payload.get('execution_ok') is False or payload.get('reward') is None:
        raise RuntimeError('Held-out infrastructure failure recorded; stop without model repair or score-based retries')
def main():
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','build','repair','test','all']);p.add_argument('--task',choices=list(SPLITS)+['all'],default='all');a=p.parse_args()
    tasks=list(SPLITS) if a.task=='all' else [a.task]
    RUN.mkdir(parents=True,exist_ok=True)
    current={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
        for p in list((ROOT/'skillrevise').rglob('*.py'))+[Path(__file__),ROOT/'scripts/run_generalization_gpt52.sh',ROOT/'scripts/controlled_opus47.py']
        if p.name!='local_llm_config.py'}
    pinned=RUN/'code_sha256.json'
    if pinned.exists() and read(pinned)!=current:raise RuntimeError('Experiment code changed; retain this batch and inspect')
    if not pinned.exists():
        write(pinned,current)
        for relative in current:
            dest=RUN/'code'/relative;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/relative,dest)
    if a.stage=='prepare':
        for task in tasks:prepare(task,SPLITS[task][0])
        return
    if a.stage=='build':
        for task in tasks:build_images(prepare(task,SPLITS[task][0]))
        return
    if a.stage=='all':
        for task in tasks:
            call(sys.executable,__file__,'repair','--task',task)
            call(sys.executable,__file__,'test','--task',task)
    elif a.stage=='repair':
        if len(tasks)!=1:raise ValueError('Use all stage for independent child processes')
        repair(tasks[0])
    else:
        for task in tasks:
            for split in SPLITS[task][1:]:evaluate(task,split)
if __name__=='__main__':main()
