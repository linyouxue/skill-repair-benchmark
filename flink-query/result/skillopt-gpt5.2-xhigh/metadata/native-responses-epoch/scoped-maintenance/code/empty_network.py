"""Explicit terminal-owned empty Compose bridge reclaim candidate.

Default performs no I/O. No create/prune/disconnect/container/image/cache
operations. All container Config/Env stays in RAM. Only the three explicitly authorised
retired-target DNS configuration fields are additionally preserved privately.
No semantic equivalence, unchanged DNS or rm causality claim is made.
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
CONTROLLER_SHA='4d59e194774e86d17eb0329bad024e69927719605146ac2654ada97eb865feee'
BUILTINS={'bridge':'bridge','host':'host','none':'null'}
DESCRIPTORS=frozenset(('GraphDriver','ImageManifestDescriptor','Storage'))
AUTHORITY_MODE='terminal-retired-target-dns-observed-v1'
DNS_FIELDS=('Dns','DnsOptions','DnsSearch')
CAPACITY_SCHEMAS=frozenset(('root-limited-one-slot-operational-capacity-certificate-v2','root-limited-one-slot-operational-capacity-certificate-v3'))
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
    a=read(safe(path));require(a.get('root_approved')is True and a.get('mode')==AUTHORITY_MODE,'root reclaim-only scope')
    require(a['caretaker_sha256']==sha(Path(__file__)),'caretaker source changed')
    require(a.get('target_retired')is True and a.get('target_never_reused')is True and a.get('next_trial_requires_fresh_container')is True,'exact retired never-reuse authority')
    require(type(a.get('container_id'))is str and re.fullmatch('[a-f0-9]{64}',a['container_id'])and a.get('retired_container_id')==a['container_id'],'retired authority CID')
    require(re.fullmatch('[a-f0-9]{32}',a['nonce'])is not None,'nonce')
    expiry=datetime.fromisoformat(a['expires_at']);require(expiry.tzinfo is not None and 0<(expiry-datetime.now(timezone.utc)).total_seconds()<=1800,'authority expired')
    cap=safe(a['capacity_certificate_file']);require(cap.parent==BATCH/'startup_checks/lifecycle-one-slot' and re.fullmatch(r'ROOT_C4_[A-Z0-9_]+_ONE_SLOT_OPERATIONAL_CAPACITY_CERTIFICATE\.json',cap.name),'named C4 operational capacity certificate')
    require(sha(cap)==a['capacity_certificate_sha256'],'capacity certificate changed');cv=read(cap)
    require(cv.get('schema')in CAPACITY_SCHEMAS,'known operational capacity schema')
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
    require(monitor.get('capacity_result_sha256')==a['capacity_certificate_sha256'],'capacity certificate not actual startup evidence')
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


def dns_envelope(container):
    host=container.get('HostConfig')
    require(type(host)is dict,'target HostConfig shape')
    return {key:({'present':True,'value':deepcopy(host[key])}if key in host else{'present':False})for key in DNS_FIELDS}


def dns_public_rows(before,after):
    def field_type(entry):
        if not entry['present']:return 'absent'
        value=entry['value']
        return 'null'if value is None else type(value).__name__
    return [{'path':'/HostConfig/'+key,'before_type':field_type(before[key]),'after_type':field_type(after[key]),
             'before_sha256':digest(before[key]),'after_sha256':digest(after[key]),'changed':not same(before[key],after[key])}for key in DNS_FIELDS]


def retired_target_configuration(container):
    value=configured_container(container)
    require(type(value.get('HostConfig'))is dict,'retired target HostConfig shape')
    value['HostConfig']={key:item for key,item in value['HostConfig'].items()if key not in DNS_FIELDS}
    return value


def execute(path):
    a,expected,execution,private=admit(path)
    result={'schema':'terminal-retired-target-empty-network-reclaim-DNS-observed-v1','mode':'reclaim-retired-target-DNS-observed','passed':False,
        'authority_sha256':sha(path),'caretaker_sha256':sha(Path(__file__)),'model_calls':0,'container_mutations_requested':0,'old_network_mutations_requested':0,
        'errors':[],'guard_codes':[],'comparison_exceptions':{'task_network':['Status'],'builtin_network':['Id','Created','Status'],'container_top_level':sorted(DESCRIPTORS),'Mounts':'complete entries sorted only by unique Destination'},
        'retired_target_DNS_observed_configuration_fields':['/HostConfig/'+key for key in DNS_FIELDS],
        'retired_target_full_configuration_unchanged_claimed':False,'DNS_semantic_equivalence_or_rm_causality_claimed':False,
        'future_container_reuse_authorized':False,'old_optional_storage_or_filesystem_identity_claimed':False,'original_failed_capacity_reports_overridden':False}
    before=None;after=None;run=None;originals=None;target=None;cid=a['container_id'];project=None;before_dns=None;protected={};paths=[];baseline_errors=[]
    def fail(exc):
        result['errors'].append(type(exc).__name__)
        if isinstance(exc,GuardError):result['guard_codes'].append(exc.code)
    # Capture integrity baselines independently, before any Docker operation.
    # An incomplete baseline prevents the sole mutation; available protected
    # originals are still checked independently in finally.
    try:run=safe(a['run_output']);originals=inventory(run)
    except BaseException as exc:baseline_errors.append('native baseline');fail(exc)
    for item in (path,Path(__file__),a['capacity_certificate_file'],a['original_network_reference_file'],a['terminal_review_file'],a['monitor_source_file'],a['context_review_file'],a['context_manifest_file'],a['context_adoption_file']):
        try:paths.append(safe(item))
        except BaseException as exc:baseline_errors.append('protected path');fail(exc)
    try:
        context_manifest=safe(a['context_manifest_file']);artifacts=read(context_manifest).get('candidate_artifact_sha256')
        require(type(artifacts)is dict and set(artifacts)=={'native-results.original.jsonl','full-context-exchanges.candidate.jsonl'},'exact baseline context artifacts')
        paths.extend(safe(context_manifest.parent/name)for name in artifacts)
    except BaseException as exc:baseline_errors.append('context artifact baseline');fail(exc)
    if a['terminal_outcome']=='quarantined':
        try:paths.extend([safe(a['native_ledger_file']),*(safe(a['quarantine_record'])/name for name in a['quarantine_controls_sha256'])])
        except BaseException as exc:baseline_errors.append('quarantine baseline');fail(exc)
    for item in dict.fromkeys(paths):
        try:protected[str(item)]=sha(item)
        except BaseException as exc:baseline_errors.append('protected hash');fail(exc)
    result['protected_control_and_context_sha256']=protected
    try:
        require(not baseline_errors,'integrity baseline incomplete')
        require(not docker('ps','-q').strip(),'running container prevents maintenance')
        before=snapshot(private,'before');defaults,tasks=split_networks(before['networks'])
        target=a['network_id'];require(type(target)is str and re.fullmatch('[a-f0-9]{64}',target)is not None and target not in expected,'new target ID')
        require(set(tasks)==set(expected)|{target}and len(before['ids'])==29,'only one new current-run network')
        require(sorted(before['containers'])==sorted(a['expected_container_ids']),'exact approved container IDs')
        for identity,reference in expected.items():
            n=tasks[identity]
            require(hashlib.sha256(n['Name'].encode()).hexdigest()==reference['name_sha256']and n['Driver']==reference['driver']and n['Scope']==reference['scope']and len(n.get('Containers')or{})==reference['endpoints'],'protected task network reference identity')
        result.update(before_network_ids=before['ids'],before_raw_network_file=before['raw_network_file'],before_raw_network_sha256=before['raw_network_sha256'],container_ids_before=sorted(before['containers']),all_container_before_critical_hashes={i:digest(configured_container(v))for i,v in before['containers'].items()})
        checked_run,checked_originals,cid,project,value,context_files=terminal(a,before['containers'])
        require(checked_run==run and checked_originals==originals,'terminal source baseline drift')
        require(cid in a['expected_container_ids'],'owned CID in approved inventory')
        n=tasks[target];require(n['Name']==project+'_default'and n.get('Labels',{}).get('com.docker.compose.project')==project and not(n.get('Containers')or{})and n['Driver']=='bridge'and n['Scope']=='local','owned empty Compose bridge')
        refs=[i for i,v in before['containers'].items()if references(v,target,n['Name'])];require(set(refs)<={cid},'non-target container references network')
        result.update(target_network_id=target,container_id=cid,rollout_id=project,run_output=str(run),run_original_files_sha256=originals,stopped_container_references_to_target=refs)
        before_dns=dns_envelope(value)
        private_write(private/'retired-target-dns-before.json',before_dns)
        result['retired_target_dns_before_private_sha256']=sha(private/'retired-target-dns-before.json')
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
        groups={}
        def check_group(name,fn):
            try:fn();groups[name]={'attempted':True,'passed':True}
            except BaseException as exc:groups[name]={'attempted':True,'passed':False};fail(exc)
        def after_observation():
            nonlocal after
            after=snapshot(private,'after')
            result.update(after_network_ids=after['ids'],after_raw_network_file=after['raw_network_file'],after_raw_network_sha256=after['raw_network_sha256'],container_ids_after=sorted(after['containers']),all_container_after_critical_hashes={i:digest(configured_container(v))for i,v in after['containers'].items()})
        check_group('after_observation',after_observation)
        def network_checks():
            require(before is not None and after is not None,'network snapshots required')
            defaults,tasks=split_networks(before['networks']);newdefaults,newtasks=split_networks(after['networks']);retained={i:n for i,n in tasks.items()if i!=target}
            result['nonbuiltin_critical_changed_paths']={i:changes(configured_network(retained.get(i,{})),configured_network(newtasks.get(i,{})))for i in set(retained)|set(newtasks)if not same(configured_network(retained.get(i,{})),configured_network(newtasks.get(i,{})))}
            result['builtin_all_changed_paths']={name:changes(defaults[name],newdefaults[name])for name in BUILTINS if not same(defaults[name],newdefaults[name])}
            require(set(newtasks)==set(retained)==set(expected)and len(after['ids'])==28,'return to protected25 plus3 builtins')
            require(not result['nonbuiltin_critical_changed_paths'],'protected task network configuration changed')
            require(all(same(configured_network(defaults[name],True),configured_network(newdefaults[name],True))for name in BUILTINS),'builtin change outside Id Created Status')
            result['all_protected_network_critical_fields_unchanged']=True
        check_group('network_postconditions',network_checks)
        def dns_observation():
            require(before_dns is not None and after is not None and cid in after['containers'],'retired target DNS before and after required')
            after_dns=dns_envelope(after['containers'][cid]);private_write(private/'retired-target-dns-after.json',after_dns)
            result['retired_target_dns_after_private_sha256']=sha(private/'retired-target-dns-after.json')
            result['retired_target_DNS_observations']=dns_public_rows(before_dns,after_dns)
        check_group('retired_target_DNS_observation',dns_observation)
        def container_checks():
            require(before is not None and after is not None and project is not None,'container snapshots and owned identity required')
            require(set(after['containers'])==set(before['containers'])==set(a['expected_container_ids']),'container added or removed')
            adjusted=deepcopy(after['containers']);expected_target=deepcopy(before['containers'][cid])
            old_members=(expected_target.get('NetworkSettings')or{}).get('Networks')or{}
            new_members=(adjusted[cid].get('NetworkSettings')or{}).get('Networks')or{}
            require(same(new_members,old_members)or same(new_members,{k:v for k,v in old_members.items()if k!=project+'_default'}),'other target container membership changed')
            if 'NetworkSettings'in expected_target and 'Networks'in expected_target['NetworkSettings']:expected_target['NetworkSettings']['Networks']=deepcopy(new_members)
            changed={}
            for identity,value in before['containers'].items():
                oldvalue=retired_target_configuration(expected_target)if identity==cid else configured_container(value)
                newvalue=retired_target_configuration(adjusted[identity])if identity==cid else configured_container(adjusted[identity])
                if not same(oldvalue,newvalue):changed[identity]=changes(oldvalue,newvalue)
            result['container_critical_changed_paths']=changed
            require(not changed,'container change outside retired target DNS and prior scope')
            result.update(all_non_target_critical_configuration_unchanged=True,retired_target_configuration_except_observed_DNS_unchanged=True)
        check_group('container_postconditions',container_checks)
        check_group('no_running_containers',lambda:require(not docker('ps','-q').strip(),'container started during maintenance'))
        # File-set validation and EVERY individual hash are independent of all
        # metadata groups and each other. No hashing all(generator) short-circuit.
        native_checks={}
        def native_set_check():
            require(run is not None and originals is not None,'native integrity baseline required')
            members=set()
            for member in run.rglob('*'):
                require(not member.is_symlink(),'post native source symlink')
                if member.is_file():members.add(member.relative_to(run).as_posix())
            require(members==set(originals),'original run file set changed')
        check_group('native_file_set',native_set_check)
        for name,expected_sha in (originals or{}).items():
            item={'attempted':True,'passed':False}
            try:
                member=run/name;require(not member.is_symlink(),'post native source symlink');item['actual_sha256']=sha(member)
                require(item['actual_sha256']==expected_sha,'original run file hash changed');item['passed']=True
            except BaseException as exc:fail(exc)
            native_checks[name]=item
        result['native_original_hash_checks']=native_checks
        result['run_originals_unchanged']=bool(originals)and groups['native_file_set']['passed']and len(native_checks)==len(originals)and all(v['passed']for v in native_checks.values())
        protected_checks={}
        for name in dict.fromkeys(str(item)for item in paths):
            item={'attempted':True,'passed':False}
            try:
                member=safe(name);item['actual_sha256']=sha(member)
                require(name in protected and item['actual_sha256']==protected[name],'source control or context file changed');item['passed']=True
            except BaseException as exc:fail(exc)
            protected_checks[name]=item
        result['protected_control_and_context_hash_checks']=protected_checks
        result['all_original_native_source_context_hash_checks_attempted']=originals is not None and len(native_checks)==len(originals)and len(protected_checks)==len(set(str(item)for item in paths))and not baseline_errors
        result['all_protected_control_and_context_files_unchanged']=bool(protected)and len(protected_checks)==len(protected)and all(v['passed']for v in protected_checks.values())
        require_success=lambda:require(result.get('exact_target_remove_returned_success')is True,'actual exact remove success required')
        check_group('exact_remove_success',require_success)
        result['postcheck_groups']=groups
        result['raw_network_snapshots_private_only']=True
        result['passed']=not result['errors']
        out=execution/'RESULT.json';private_write(out,result)
    print(json.dumps({'mode':result['mode'],'passed':result['passed'],'result_file':str(out),'result_sha256':sha(out),'guard_codes':result['guard_codes'],'model_calls':0}))
    return 0 if result['passed']else 1


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--execute',action='store_true');parser.add_argument('--authority',type=Path);args=parser.parse_args(argv)
    if not args.execute:print(json.dumps({'dry_run':True,'reads_or_processes_or_mutations':0}));return 0
    require(args.authority is not None,'explicit root authority required')
    with (BATCH/'supervisor.lock').open('a')as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        return execute(args.authority)
if __name__=='__main__':raise SystemExit(main())
