"""Explicit terminal-owned empty Compose bridge reclaim candidate.

Default performs no I/O. No create/prune/disconnect/container/image/cache
operations. All container Config/Env stays in RAM; only hashes are persisted.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[5]
BATCH=ROOT/'experiments/gpt52-generalization-xhigh-20261219'
CONTROLLER_SHA='b6f308f209c452449dcfa23ca4053c4ec36709aae66890ad58b582c0291dff6d'
BUILTINS={'bridge':'bridge','host':'host','none':'null'}
DESCRIPTORS=frozenset(('GraphDriver','ImageManifestDescriptor','Storage'))
CAPACITY_CERT_SHA='d52af75d75c056ec30cc6247dc5a43116171faf180f6085eeaa74c60900f41c2'
NETWORK_REFERENCE_SHA='ed8e9af98ef24510d87f8e591b40254a5ec37fec29825de2b4efbcfb65eef933'

class GuardError(ValueError):
    def __init__(self,code):self.code=code;super().__init__(code)
def require(ok,why):
    if not ok:raise GuardError(why)
def encoded(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def digest(value):return hashlib.sha256(encoded(value)).hexdigest()
def same(a,b):return encoded(a)==encoded(b)
def read(path):return json.loads(path.read_bytes())
def docker(*args):return subprocess.run(['docker',*args],capture_output=True,text=True,check=True).stdout
def references(value,network_id,network_name):
    memberships=(value.get('NetworkSettings')or{}).get('Networks')or{}
    mode=(value.get('HostConfig')or{}).get('NetworkMode')
    return mode in(network_id,network_id[:12],network_name)or network_name in memberships or any(v.get('NetworkID')==network_id for v in memberships.values())
def safe(path):
    p=Path(path)
    require(p.is_absolute() and '..'not in p.parts and p.is_relative_to(BATCH),'bounded evidence path')
    for node in (p,*p.parents):
        require(not node.is_symlink(),'symlink evidence')
        if node==BATCH:break
    return p
def alive(pid):
    require(type(pid)is int and pid>1,'owned PID')
    try:os.kill(pid,0)
    except ProcessLookupError:return False
    return True
def inventory(directory):
    files={}
    for p in directory.rglob('*'):
        require(not p.is_symlink(),'run evidence symlink')
        if p.is_file():files[p.relative_to(directory).as_posix()]=sha(p)
    return files

def private_write(path,value):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600)
    with os.fdopen(fd,'wb')as stream:
        stream.write(encoded(value));stream.flush();os.fsync(stream.fileno())

def changes(a,b,path=''):
    if same(a,b):return []
    if type(a)is dict and type(b)is dict:
        out=[]
        for k in sorted(set(a)|set(b)):
            p=path+'/'+str(k).replace('~','~0').replace('/','~1')
            out+=([p]if k not in a or k not in b else changes(a[k],b[k],p))
        return out
    if type(a)is list and type(b)is list and len(a)==len(b):
        return [p for i,(x,y)in enumerate(zip(a,b))for p in changes(x,y,path+'/'+str(i))]
    return [path or '/']

def configured_container(value):
    result=deepcopy(value)
    for key in DESCRIPTORS:result.pop(key,None)
    mounts=result.get('Mounts')
    require(type(mounts)is list and all(type(m)is dict and type(m.get('Destination'))is str for m in mounts),'typed_mounts')
    require(len({m['Destination']for m in mounts})==len(mounts),'unique_mount_destinations')
    result['Mounts']=sorted(mounts,key=lambda m:m['Destination'])
    return result

def container_projection(value):
    result=configured_container(value)
    network=result.pop('NetworkSettings',None)or{}
    result['NetworkSettings_except_Networks']={k:v for k,v in network.items()if k!='Networks'}
    return {k:digest(v)for k,v in result.items()}

def split_networks(networks):
    require(len({n['Id']for n in networks})==len(networks),'network_id_duplicate')
    defaults={};tasks={}
    for n in networks:
        if n['Name']in BUILTINS:
            require(n['Name']not in defaults and n['Driver']==BUILTINS[n['Name']]and n['Scope']=='local'and not(n.get('Containers')or{}),'builtin_network_identity')
            if n['Name']=='bridge':require(n.get('Options',{}).get('com.docker.network.bridge.default_bridge')=='true','builtin_bridge_default_option')
            defaults[n['Name']]=n
        else:tasks[n['Id']]=n
    require(set(defaults)==set(BUILTINS),'exact_three_builtins')
    return defaults,tasks

def configured_network(n,builtin=False):return {k:v for k,v in n.items()if k not in (('Id','Created','Status')if builtin else('Status',))}

def snapshot(private,phase):
    ids=sorted(docker('network','ls','-q','--no-trunc').split());require(len(ids)==len(set(ids)),'network_list_duplicate')
    nets=json.loads(docker('network','inspect',*ids));require(sorted(n['Id']for n in nets)==ids,'network_inspection_coverage')
    path=private/(phase+'-networks.json');private_write(path,nets)
    cids=sorted(docker('ps','-aq','--no-trunc').split());values=json.loads(docker('inspect',*cids))if cids else[]
    containers={v['Id']:v for v in values};require(sorted(containers)==cids and len(values)==len(cids),'container_inspection_coverage')
    for v in containers.values():configured_container(v)
    return {'ids':ids,'networks':nets,'containers':containers,'raw_network_file':str(path),'raw_network_sha256':sha(path)}

def admit(path):
    a=read(safe(path));require(a.get('root_approved')is True and a.get('mode')=='terminal-reclaim-v2','root reclaim-only scope')
    require(a['caretaker_sha256']==sha(Path(__file__)),'caretaker source changed')
    require(re.fullmatch('[a-f0-9]{32}',a['nonce'])is not None,'nonce')
    expiry=datetime.fromisoformat(a['expires_at']);require(expiry.tzinfo is not None and 0<(expiry-datetime.now(timezone.utc)).total_seconds()<=1800,'authority expired')
    cap=safe(a['capacity_certificate_file']);require(sha(cap)==a['capacity_certificate_sha256']==CAPACITY_CERT_SHA,'capacity certificate changed');cv=read(cap)
    require(cv.get('root_adopted')is True and cv.get('passed')is True and cv.get('mode')=='capacity','root limited capacity property')
    ref=safe(a['original_network_reference_file']);require(sha(ref)==a['original_network_reference_sha256']==NETWORK_REFERENCE_SHA,'network reference changed')
    expected={i:v for i,v in read(ref)['networks_safe_projection'].items()if not v['default_network']};require(len(expected)==25,'protected25 tasks')
    expected_cids=a['expected_container_ids'];require(type(expected_cids)is list and len(set(expected_cids))==len(expected_cids)and all(type(i)is str and re.fullmatch('[a-f0-9]{64}',i)for i in expected_cids),'explicit container inventory')
    execution=Path(__file__).parent/'synthetic-or-root-executions'/a['nonce'];execution.mkdir(parents=True,mode=0o700,exist_ok=False)
    require(not execution.is_symlink()and execution.stat().st_uid==os.geteuid()and execution.stat().st_mode&0o777==0o700,'owned execution directory')
    private=execution/'.private';private.mkdir(mode=0o700)
    private_write(execution/'AUTHORITY_CONSUMED.json',{'authority_sha256':sha(path),'source_sha256':sha(Path(__file__)),'claimed_before_mutation':True,'mode':a['mode']})
    return a,expected,execution,private


def terminal(a,container_before):
    run=safe(a['run_output']);originals=inventory(run)
    plan=read(run/'EXECUTION_PLAN.json');slot=next(s for s in plan['tasks']['flink-query']['slots']if s['split']==a['split'] and s['trial']==a['trial'])
    project=hashlib.sha256(slot['label'].encode()).hexdigest()[:12]+'-'+slot['label'];require(a['rollout_id']==project,'rollout project identity')
    require(run==BATCH/'runs/flink-query'/a['split']/('run_%02d'%a['trial'] if slot.get('attempt',1)==1 else 'run_%02d_attempt_%02d'%(a['trial'],slot['attempt'])),'exact planned run path')
    audit_file=safe(a['terminal_review_file']);require(sha(audit_file)==a['terminal_review_sha256'],'terminal review changed');audit=read(audit_file)
    require(audit.get('review_complete')is True and audit.get('execution_controller_sha256')==CONTROLLER_SHA and audit.get('execution_plan_sha256')==sha(run/'EXECUTION_PLAN.json'),'exact terminal independent review')
    if a['terminal_outcome']=='healthy':
        require(audit.get('healthy')is True,'healthy review')
        require(audit.get('task')==audit.get('task_id')=='flink-query'and audit.get('output')==str(run)and audit.get('rollout_id')==project and audit.get('rollout_dir')==str(run/'jobs/skillopt'/project),'healthy audit run identity')
        require((audit.get('split'),audit.get('trial'),audit.get('attempt'))==(a['split'],a['trial'],slot.get('attempt',1)),'healthy audit slot identity')
        ledger=audit.get('source_files_sha256');require(type(ledger)is dict and set(originals)==set(ledger)|{'INDEPENDENT_AUDIT.json'}and all(originals[k]==v for k,v in ledger.items()),'healthy complete native ledger')
    else:
        require(a['terminal_outcome']=='quarantined' and audit.get('healthy')is False,'quarantine review')
        q=safe(a['quarantine_record']);expected=a['quarantine_controls_sha256'];require(set(expected)=={'ADMINISTRATIVE_STOP_REQUEST.json','INDEPENDENT_QUARANTINE_REVIEW.json','ORIGINAL_PLAN_SLOT.json','ORIGINAL_STATUS_ROW.json','PRESERVED_FILES.json'}and all(sha(q/n)==h for n,h in expected.items()),'exact preserved quarantine controls')
        ledger_path=safe(a['native_ledger_file']);require(sha(ledger_path)==a['native_ledger_sha256']==audit.get('native_ledger_sha256'),'terminal native ledger link')
        ledger=read(ledger_path);require(ledger['root']==str(run)and set(ledger['files'])==set(originals)and all(originals[k]==v['sha256']for k,v in ledger['files'].items()),'quarantined complete native ledger')
        saved=read(q/'PRESERVED_FILES.json');require(saved['original_run']==str(run)and saved['files_sha256']==originals,'quarantine preservation run binding')
        original_slot=read(q/'ORIGINAL_PLAN_SLOT.json');require(all(original_slot.get(k)==v for k,v in slot.items()),'quarantine planned slot binding')
        original_row=read(q/'ORIGINAL_STATUS_ROW.json');require(original_row.get('output')==str(run)and (original_row.get('task'),original_row.get('split'),original_row.get('trial'),original_row.get('attempt',1))==('flink-query',a['split'],a['trial'],slot.get('attempt',1)),'quarantine status identity')
    monitor=read(run/'OUTER_MONITOR_EXECUTION.json')
    monitor_source=safe(a['monitor_source_file'])
    require(sha(monitor_source)==a['monitor_source_sha256']==monitor.get('monitor_sha256')and monitor.get('worker_controller_sha256')==CONTROLLER_SHA and monitor.get('plan_sha256')==sha(run/'EXECUTION_PLAN.json'),'terminal outer monitor source identity')
    require(type(monitor.get('worker_exit_code'))is int and monitor.get('worker_pid')==a['worker_pid']and not alive(a['worker_pid']),'owned worker not terminal')
    runtime=read(run/'gateway-native-responses/NATIVE_RESPONSES_RUNTIME.json')
    proxies=runtime['runtimes'];require(len(proxies)<=1,'ambiguous native proxy')
    if proxies:
        proxy=proxies[0];require(proxy.get('process_pid')==a['proxy_pid']and proxy['captures'][-1].get('proxy_process_exited')is True and not alive(a['proxy_pid']),'owned proxy not terminal')
    else:require(a['proxy_pid']is None,'unproven proxy PID')
    stop=read(run/'RESOURCE_STOP.json');require(stop.get('background_thread_stopped_before_container_stop')is True,'resource thread not drained')
    cid=a['container_id'];require(re.fullmatch('[a-f0-9]{64}',cid)is not None,'full container ID')
    value=container_before[cid];require(value['State']['Running']is False and value['State'].get('Paused')is False and value['State'].get('Restarting')is False and value['Config']['Labels'].get('com.docker.compose.project')==project,'owned stopped container')
    context_file=safe(a['context_review_file']);require(sha(context_file)==a['context_review_sha256'],'context review changed');context=read(context_file)
    manifest=safe(a['context_manifest_file']);require(sha(manifest)==a['context_manifest_sha256']==context.get('reviewed_manifest_sha256'),'context manifest changed')
    require(context.get('review_complete')is True and context.get('ready_for_context_evidence')is True and context.get('blocking_findings')==[],'complete context independent review')
    require(context.get('run_output')==str(run)and context.get('rollout_id')==project and context.get('execution_controller_sha256')==CONTROLLER_SHA and context.get('execution_plan_sha256')==sha(run/'EXECUTION_PLAN.json')and context.get('native_audit_sha256')==a['terminal_review_sha256'],'context native run binding')
    context_adoption=safe(a['context_adoption_file']);require(sha(context_adoption)==a['context_adoption_sha256'],'context adoption changed');adopted=read(context_adoption)
    require(adopted.get('root_adopted_for_benchmark_context_evidence')is True and adopted.get('complete_per_call_context_verified')is True and adopted.get('manifest_sha256')==sha(manifest)and adopted.get('independent_review_sha256')==sha(context_file),'root context evidence adoption')
    context=read(manifest)
    artifacts=context.get('candidate_artifact_sha256')
    require(type(artifacts)is dict and set(artifacts)=={'native-results.original.jsonl','full-context-exchanges.candidate.jsonl'},'exact existing context artifacts')
    context_files={manifest:sha(manifest)}
    for name,expected_sha in artifacts.items():
        artifact=safe(manifest.parent/name);require(sha(artifact)==expected_sha,'context artifact hash')
        context_files[artifact]=expected_sha
    return run,originals,cid,project,value,context_files


def execute(path):
    a,expected,execution,private=admit(path)
    result={'schema':'terminal-owned-empty-network-reclaim-v2','mode':'reclaim','passed':False,'authority_sha256':sha(path),'caretaker_sha256':sha(Path(__file__)),'model_calls':0,'container_mutations_requested':0,'old_network_mutations_requested':0,'errors':[],'guard_codes':[],'comparison_exceptions':{'task_network':['Status'],'builtin_network':['Id','Created','Status'],'container_top_level':sorted(DESCRIPTORS),'Mounts':'complete entries sorted only by unique Destination'},'old_optional_storage_or_filesystem_identity_claimed':False,'original_failed_capacity_reports_overridden':False}
    before=None;run=None;originals=None;target=None;cid=None;protected={}
    def fail(exc):
        result['errors'].append(type(exc).__name__)
        if isinstance(exc,GuardError):result['guard_codes'].append(exc.code)
    try:
        require(not docker('ps','-q').strip(),'running container prevents maintenance')
        before=snapshot(private,'before');defaults,tasks=split_networks(before['networks'])
        target=a['network_id'];require(type(target)is str and re.fullmatch('[a-f0-9]{64}',target)is not None and target not in expected,'new target ID')
        require(set(tasks)==set(expected)|{target}and len(before['ids'])==29,'only one new current-run network')
        require(sorted(before['containers'])==sorted(a['expected_container_ids']),'exact approved container IDs')
        for identity,reference in expected.items():
            n=tasks[identity]
            require(hashlib.sha256(n['Name'].encode()).hexdigest()==reference['name_sha256']and n['Driver']==reference['driver']and n['Scope']==reference['scope']and len(n.get('Containers')or{})==reference['endpoints'],'protected task network reference identity')
        result.update(before_network_ids=before['ids'],before_raw_network_file=before['raw_network_file'],before_raw_network_sha256=before['raw_network_sha256'],container_ids_before=sorted(before['containers']),all_container_before_critical_hashes={i:digest(configured_container(v))for i,v in before['containers'].items()})
        run,originals,cid,project,value,context_files=terminal(a,before['containers'])
        paths=[safe(path),Path(__file__),safe(a['capacity_certificate_file']),safe(a['original_network_reference_file']),safe(a['terminal_review_file']),safe(a['monitor_source_file']),safe(a['context_review_file']),safe(a['context_adoption_file']),*context_files]
        if a['terminal_outcome']=='quarantined':paths+=[safe(a['native_ledger_file']),*(safe(a['quarantine_record'])/n for n in a['quarantine_controls_sha256'])]
        protected={str(p):sha(p)for p in paths};result['protected_control_and_context_sha256']=protected
        require(cid in a['expected_container_ids'],'owned CID in approved inventory')
        n=tasks[target];require(n['Name']==project+'_default'and n.get('Labels',{}).get('com.docker.compose.project')==project and not(n.get('Containers')or{})and n['Driver']=='bridge'and n['Scope']=='local','owned empty Compose bridge')
        refs=[i for i,v in before['containers'].items()if references(v,target,n['Name'])];require(set(refs)<={cid},'non-target container references network')
        result.update(target_network_id=target,container_id=cid,rollout_id=project,run_output=str(run),run_original_files_sha256=originals,stopped_container_references_to_target=refs)
        # Re-read the exact target and all container references immediately before
        # the sole mutation. No source/guard can create or disconnect anything.
        current=json.loads(docker('network','inspect',target))[0]
        require(same(configured_network(current),configured_network(n))and not(current.get('Containers')or{}),'target changed before removal')
        current_cids=sorted(docker('ps','-aq','--no-trunc').split());require(current_cids==sorted(before['containers']),'container inventory changed before removal')
        current_values={v['Id']:v for v in json.loads(docker('inspect',*current_cids))}if current_cids else{}
        require(set(current_values)==set(before['containers'])and all(same(configured_container(current_values[i]),configured_container(v))for i,v in before['containers'].items()),'container critical metadata changed before removal')
        require(not any(i!=cid and references(v,target,n['Name'])for i,v in current_values.items()),'foreign reference before removal')
        require(not docker('ps','-q').strip()and not alive(a['worker_pid'])and(a['proxy_pid']is None or not alive(a['proxy_pid'])),'live process before removal')
        journal=execution/'OPERATIONS.jsonl'
        # Exclusive durable intent is preserved even if Docker or postchecks fail.
        private_write(journal,{'intent':['network','rm',target],'at_utc':datetime.now(timezone.utc).isoformat(),'authority_sha256':sha(path),'no_other_mutation_authorized':True})
        result['exact_target_remove_attempted']=True
        docker('network','rm',target);result['exact_target_remove_returned_success']=True
    except BaseException as exc:fail(exc)
    finally:
        try:
            after=snapshot(private,'after');newdefaults,newtasks=split_networks(after['networks'])
            result.update(after_network_ids=after['ids'],after_raw_network_file=after['raw_network_file'],after_raw_network_sha256=after['raw_network_sha256'],container_ids_after=sorted(after['containers']),all_container_after_critical_hashes={i:digest(configured_container(v))for i,v in after['containers'].items()})
            require(before is not None,'before snapshot required');defaults,tasks=split_networks(before['networks']);retained={i:n for i,n in tasks.items()if i!=target}
            result['nonbuiltin_critical_changed_paths']={i:changes(configured_network(retained.get(i,{})),configured_network(newtasks.get(i,{})))for i in set(retained)|set(newtasks)if not same(configured_network(retained.get(i,{})),configured_network(newtasks.get(i,{})))}
            result['builtin_all_changed_paths']={name:changes(defaults[name],newdefaults[name])for name in BUILTINS if not same(defaults[name],newdefaults[name])}
            require(set(newtasks)==set(retained)==set(expected)and len(after['ids'])==28,'return to protected25 plus3 builtins')
            require(not result['nonbuiltin_critical_changed_paths'],'protected task network configuration changed')
            require(all(same(configured_network(defaults[name],True),configured_network(newdefaults[name],True))for name in BUILTINS),'builtin change outside Id Created Status')
            require(set(after['containers'])==set(before['containers'])==set(a['expected_container_ids']),'container added or removed')
            adjusted=deepcopy(after['containers']);expected_target=deepcopy(before['containers'][cid])if cid is not None else None
            if cid is not None:
                old_members=(expected_target.get('NetworkSettings')or{}).get('Networks')or{}
                new_members=(adjusted[cid].get('NetworkSettings')or{}).get('Networks')or{}
                require(same(new_members,old_members)or same(new_members,{k:v for k,v in old_members.items()if k!=project+'_default'}),'other target container membership changed')
                if 'NetworkSettings'in expected_target and 'Networks'in expected_target['NetworkSettings']:
                    expected_target['NetworkSettings']['Networks']=deepcopy(new_members)
            changed={}
            for i,v in before['containers'].items():
                expected_value=expected_target if i==cid else v
                if not same(configured_container(expected_value),configured_container(adjusted[i])):changed[i]=changes(configured_container(expected_value),configured_container(adjusted[i]))
            result['container_critical_changed_paths']=changed
            require(not changed,'container change outside descriptors Mounts order exact target membership')
            require(not docker('ps','-q').strip(),'container started during maintenance')
            if run is not None:require(inventory(run)==originals,'original run files changed')
            require(all(sha(Path(p))==value for p,value in protected.items()),'source control or context files changed')
            require(result.get('exact_target_remove_returned_success')is True,'actual exact remove success required')
            result.update(all_protected_network_critical_fields_unchanged=True,all_container_critical_fields_unchanged=True,run_originals_unchanged=True,raw_network_snapshots_private_only=True)
        except BaseException as exc:fail(exc)
        result['passed']=not result['errors']
        out=execution/'RESULT.json';private_write(out,result)
    print(json.dumps({'mode':'reclaim','passed':result['passed'],'result_file':str(out),'result_sha256':sha(out),'guard_codes':result['guard_codes'],'model_calls':0}))
    return 0 if result['passed']else 1


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--execute',action='store_true');parser.add_argument('--authority',type=Path);args=parser.parse_args(argv)
    if not args.execute:print(json.dumps({'dry_run':True,'reads_or_processes_or_mutations':0}));return 0
    require(args.authority is not None,'explicit root authority required')
    with (BATCH/'supervisor.lock').open('a')as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        return execute(args.authority)
if __name__=='__main__':raise SystemExit(main())
