"""One new bridge only; preserve typed configuration and raw network evidence.

Only observed Mounts ordering and builtin network Id/Created renewal are
non-semantic exceptions. No task network, container, image or volume cleanup.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[4]
BATCH=ROOT/'experiments/gpt52-generalization-xhigh-20261219'
BUILTINS={'bridge':'bridge','host':'host','none':'null'}


class GuardError(ValueError):
    def __init__(self,code):self.code=code;super().__init__(code)


def require(value,code):
    if not value:raise GuardError(code)


def encoded(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def digest(value):return hashlib.sha256(encoded(value)).hexdigest()
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):return json.loads(path.read_bytes())
def same(a,b):return encoded(a)==encoded(b)
def docker(*args):return subprocess.run(['docker',*args],check=True,capture_output=True,text=True).stdout


def private_write(path,value):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600)
    with os.fdopen(fd,'wb')as stream:stream.write(encoded(value));stream.flush();os.fsync(stream.fileno())


def changes(before,after,path=''):
    if same(before,after):return []
    if type(before)is dict and type(after)is dict:
        result=[]
        for key in sorted(set(before)|set(after)):
            child=path+'/'+str(key).replace('~','~0').replace('/','~1')
            result+=([child]if key not in before or key not in after else changes(before[key],after[key],child))
        return result
    if type(before)is list and type(after)is list and len(before)==len(after):
        return [p for i,(a,b)in enumerate(zip(before,after))for p in changes(a,b,path+'/'+str(i))]
    return [path or '/']


def split_networks(networks):
    require(len({n['Id']for n in networks})==len(networks),'network_id_duplicate')
    defaults={};others={}
    for n in networks:
        if n['Name']in BUILTINS:
            require(n['Name']not in defaults and n['Driver']==BUILTINS[n['Name']]and n['Scope']=='local'and not(n.get('Containers')or{}),'builtin_network_identity')
            if n['Name']=='bridge':require(n.get('Options',{}).get('com.docker.network.bridge.default_bridge')=='true','builtin_bridge_default_option')
            defaults[n['Name']]=n
        else:others[n['Id']]=n
    require(set(defaults)==set(BUILTINS),'exact_three_builtin_networks')
    return defaults,others


def configured_builtin(value):return {k:v for k,v in value.items()if k not in ('Id','Created')}


def configured_container(value):
    result=deepcopy(value);mounts=result.get('Mounts')
    require(type(mounts)is list and all(type(m)is dict and type(m.get('Destination'))is str for m in mounts),'typed_mounts')
    require(len({m['Destination']for m in mounts})==len(mounts),'unique_mount_destinations')
    result['Mounts']=sorted(mounts,key=lambda m:m['Destination'])
    return result


def snapshot(private,phase):
    ids=sorted(docker('network','ls','-q','--no-trunc').split())
    networks=json.loads(docker('network','inspect',*ids))
    # Network-only raw JSON: no container Config/Env is ever persisted.
    path=private/(phase+'-networks.json');private_write(path,networks)
    cids=sorted(docker('ps','-aq','--no-trunc').split())
    values=json.loads(docker('inspect',*cids))if cids else []
    containers={v['Id']:v for v in values}
    require(sorted(containers)==cids,'container_inspection_coverage')
    return {'ids':ids,'networks':networks,'containers':containers,'raw_network_file':str(path),'raw_network_sha256':sha(path)}


def execute(authority):
    a=read(authority)
    require(a.get('root_approved')is True and a.get('mode')=='capacity-v2','root_capacity_scope')
    require(a['source_sha256']==sha(Path(__file__)),'source_changed')
    require(re.fullmatch('[a-f0-9]{32}',a['nonce'])is not None,'nonce')
    expiry=datetime.fromisoformat(a['expires_at']);require(expiry.tzinfo is not None and 0<(expiry-datetime.now(timezone.utc)).total_seconds()<=1800,'start_expired')
    base=Path(a['original_network_reference_file']);old=Path(a['container_id_reference_file'])
    require(sha(base)==a['original_network_reference_sha256']and sha(old)==a['container_id_reference_sha256'],'reference_changed')
    original=read(base);container_reference=read(old)
    expected_tasks={i:r for i,r in original['networks_safe_projection'].items()if not r['default_network']}
    expected_cids=sorted(container_reference['container_ids_before'])
    require(len(expected_tasks)==25 and len(expected_cids)==80,'reviewed_25_tasks_80_containers')
    require(not docker('ps','-q').strip(),'running_container')
    execution=Path(__file__).parent/'network-executions-v2'/a['nonce'];execution.mkdir(parents=True,exist_ok=False)
    private=ROOT/'.local/lifecycle-network-snapshots'/a['nonce'];private.mkdir(parents=True,mode=0o700,exist_ok=False)
    require(private.stat().st_uid==os.geteuid()and private.stat().st_mode&0o777==0o700 and not private.is_symlink(),'private_snapshot_directory')
    private_write(execution/'AUTHORITY_CONSUMED.json',{'authority_sha256':sha(authority),'source_sha256':sha(Path(__file__)),'claimed_before_mutation':True})
    journal=execution/'OPERATIONS.jsonl'
    def mutation(*args):
        with journal.open('a')as log:
            log.write(json.dumps({'intent':list(args),'at_utc':datetime.now(timezone.utc).isoformat()})+'\n');log.flush();os.fsync(log.fileno())
        return docker(*args)
    result={'schema':'one-slot-observed-semantics-capacity-v2','mode':'capacity','passed':False,'authority_sha256':sha(authority),'source_sha256':sha(Path(__file__)),'model_calls':0,'existing_network_or_container_mutations_requested':0,'normalization_exceptions':['Mounts permutation with unique Destination and all entries literal','Only builtin network Id/Created fields; all other keys strict'],'prior_failed_control_not_overridden':True,'errors':[],'guard_codes':[]}
    before=None;created=None;owned=False
    try:
        before=snapshot(private,'before');defaults,tasks=split_networks(before['networks'])
        require(len(before['ids'])==28 and set(tasks)==set(expected_tasks),'exact_25_task_network_ids')
        for identity,n in tasks.items():
            reference=expected_tasks[identity]
            require(hashlib.sha256(n['Name'].encode()).hexdigest()==reference['name_sha256']and n['Driver']==reference['driver']and n['Scope']==reference['scope']and len(n.get('Containers')or{})==reference['endpoints'],'task_network_reference_identity')
            require(sum('Subnet'in c and ':'not in c['Subnet']for c in n.get('IPAM',{}).get('Config')or[])==reference['IPv4_subnet_count'],'task_network_reference_subnet_count')
        require(sorted(before['containers'])==expected_cids,'all80_container_ids_preserved')
        normalized={i:configured_container(v)for i,v in before['containers'].items()}
        result.update(before_network_ids=before['ids'],before_raw_network_file=before['raw_network_file'],before_raw_network_sha256=before['raw_network_sha256'],before_container_raw_hashes={i:digest(v)for i,v in before['containers'].items()},before_container_configured_hashes={i:digest(v)for i,v in normalized.items()})
        name='skillopt-lifecycle-capacity-v2-'+a['nonce'][:12]
        created=mutation('network','create','--driver','bridge','--label','skillopt.lifecycle.capacity.v2='+a['nonce'],name).strip()
        require(re.fullmatch('[a-f0-9]{64}',created)is not None and created not in before['ids'],'fresh_created_network_id')
        n=json.loads(docker('network','inspect',created))[0]
        owned=n['Id']==created and n['Name']==name and n.get('Labels',{}).get('skillopt.lifecycle.capacity.v2')==a['nonce']and n['Driver']=='bridge'and n['Scope']=='local'and not(n.get('Containers')or{})
        require(owned,'owned_empty_new_canary')
        result.update(created_network_id=created,one_new_bridge_actually_created=True)
    except BaseException as exc:
        result['errors'].append(type(exc).__name__)
        if isinstance(exc,GuardError):result['guard_codes'].append(exc.code)
    finally:
        if created is not None and owned:
            try:
                n=json.loads(docker('network','inspect',created))[0]
                require(n['Id']==created and n.get('Labels',{}).get('skillopt.lifecycle.capacity.v2')==a['nonce']and not(n.get('Containers')or{}),'canary_changed_before_remove')
                mutation('network','rm',created);result['created_canary_removed']=True
            except BaseException as exc:
                result['errors'].append(type(exc).__name__)
                if isinstance(exc,GuardError):result['guard_codes'].append(exc.code)
        try:
            after=snapshot(private,'after');newdefaults,newtasks=split_networks(after['networks'])
            result.update(after_network_ids=after['ids'],after_raw_network_file=after['raw_network_file'],after_raw_network_sha256=after['raw_network_sha256'],after_container_raw_hashes={i:digest(v)for i,v in after['containers'].items()},after_container_configured_hashes={i:digest(configured_container(v))for i,v in after['containers'].items()})
            require(before is not None,'before_snapshot_required');defaults,tasks=split_networks(before['networks'])
            result['nonbuiltin_changed_paths']={i:changes(tasks.get(i),newtasks.get(i))for i in sorted(set(tasks)|set(newtasks))if not same(tasks.get(i),newtasks.get(i))}
            result['builtin_changed_paths']={name:changes(defaults[name],newdefaults[name])for name in BUILTINS if not same(defaults[name],newdefaults[name])}
            result['container_configured_changed_paths']={i:changes(configured_container(before['containers'][i]),configured_container(after['containers'][i]))for i in set(before['containers'])&set(after['containers'])if not same(configured_container(before['containers'][i]),configured_container(after['containers'][i]))}
            require(len(after['ids'])==28 and set(newtasks)==set(tasks)==set(expected_tasks),'return_to_same25_task_network_ids')
            require(not result['nonbuiltin_changed_paths'],'nonbuiltin_network_full_JSON_drift')
            require(all(same(configured_builtin(defaults[name]),configured_builtin(newdefaults[name]))for name in BUILTINS),'builtin_configuration_drift_outside_Id_Created')
            require(sorted(after['containers'])==sorted(before['containers'])==expected_cids,'container_ID_drift')
            require(not result['container_configured_changed_paths'],'container_drift_outside_Mounts_order')
            require(not docker('ps','-q').strip(),'container_started_during_control')
            require(result.get('one_new_bridge_actually_created')is True and result.get('created_canary_removed')is True,'actual_create_and_remove_required')
            result.update(baseline_network_ids=after['ids'],container_ids_after=expected_cids,all25_task_networks_full_JSON_unchanged=True,all80_containers_configured_JSON_unchanged=True,raw_network_snapshot_private_only=True)
        except BaseException as exc:
            result['errors'].append(type(exc).__name__)
            if isinstance(exc,GuardError):result['guard_codes'].append(exc.code)
        result['passed']=not result['errors']
        out=execution/'RESULT.json';private_write(out,result)
    print(json.dumps({'passed':result['passed'],'result_file':str(out),'result_sha256':sha(out),'guard_codes':result['guard_codes'],'model_calls':0}))
    return 0 if result['passed']else 1


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--execute',action='store_true');parser.add_argument('--authority',type=Path);args=parser.parse_args(argv)
    if not args.execute:print(json.dumps({'dry_run':True,'reads_mutations_or_processes':0}));return 0
    require(args.authority is not None,'explicit_root_authority');return execute(args.authority)


if __name__=='__main__':raise SystemExit(main())
