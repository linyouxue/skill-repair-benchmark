"""Opt-in OFFLINE certificate for an already executed full-native Flink canary.

No Docker, compiler, subprocess, network, credentials, native runtime import or
formal approval. Default CLI is dry. Fixed same-source execution185/planC141.
"""
import argparse
import ast
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import tarfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
BATCH=ROOT/'experiments/gpt52-generalization-xhigh-20261219'
DRIVER_REL='experiments/new-generalization-preflight-20261219/flink_native_canary.py'
REVIEW_REL='experiments/gpt52-generalization-xhigh-20261219/startup_checks/FLINK_NONE_STREAM_FIX_INDEPENDENT_REVIEW.json'
EXECUTION_SHA='185cfeab833cf88bef283e892445d90df9ca68ce8b6d05285ce6cc0a22b4050f'
PLAN_SHA='c1418f9aabb6e97205a4bf16f813f215161633aa4dfd5f3b04dd848a44f90640'
DRIVER_SHA='f30d7fe8a2278d1028962fb12404d9dc06fdbb894c869542d5969b220074061d'
REVIEW_SHA='6655bff479b45c9e8baae3aa242a2d82bf1fc878d38632640740b724b8258e8e'
RESOURCES_SHA='6bf98f52530388c5dc74a1e90aad22516a44316ec845a67f0f737f079f337237'
CHECKER_SHA='28659b5bdc123a49dc5528ad725f92222c24d12199d077b8d341f0747c76baa4'
JAR='target/LongestSessionPerJob-jar-with-dependencies.jar'
JAVA='src/main/java/clusterdata/query/LongestSessionPerJob.java'

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def load(path):return json.loads(Path(path).read_text())
def safe(path, within=None):
    path=Path(path).absolute();within=Path(within or ROOT).absolute()
    assert '..' not in path.parts and path.is_relative_to(within)
    assert path.resolve().is_relative_to(within.resolve())
    for node in (path,*path.parents):
        if node==ROOT.parent:break
        assert not node.is_symlink(), 'Symlink in evidence ancestry'
    assert not any(p.startswith('.env') or p=='.local' for p in path.relative_to(ROOT).parts)
    return path

def file_map(directory, mapping, *, exact=False):
    assert isinstance(mapping,dict) and mapping
    for relative,digest in mapping.items():
        rel=PurePosixPath(relative);assert not rel.is_absolute() and '..' not in rel.parts
        p=safe(directory/relative,directory);assert p.is_file() and sha(p)==digest
    if exact:
        actual={p.relative_to(directory).as_posix() for p in directory.rglob('*') if p.is_file()}
        assert not any(p.is_symlink() for p in directory.rglob('*'))
        assert actual==set(mapping)|{'ARTIFACT_MANIFEST.json'}, 'Unindexed/partial artifact set'

def pure_gates(driver):
    """Compile only five reviewed pure gates, never import run/prepare/native code."""
    names={'tuple_multiset','multiset_digest','positive_gate','negative_gate','inspect_export'}
    defs=[n for n in ast.parse(driver.read_text()).body if isinstance(n,ast.FunctionDef) and n.name in names]
    assert {n.name for n in defs}==names
    ns={'Counter':Counter,'json':json,'hashlib':hashlib,'sha':sha,'re':re,'tarfile':tarfile,
        'Path':Path,'PurePosixPath':PurePosixPath,'JAR':JAR,'EXPECTED_CORRECT':1917,'EXPECTED_TOTAL':2648,
        'EXPECTED_REWARD':1917/2648,'TUPLE':re.compile(r'\(\s*(\d+)\s*,\s*(\d+)\s*\)')}
    exec(compile(ast.fix_missing_locations(ast.Module(body=defs,type_ignores=[])),'pinned-pure-Flink-gates','exec'),ns)
    return ns

def command_record(directory, name, user, timeout):
    """Consume the deterministic execute() triplet emitted by pinned9394."""
    meta=load(directory/(name+'.meta.json'))
    assert type(meta['return_code']) is int and meta['return_code']==0, 'Native command failed: '+name
    elapsed=meta['elapsed_seconds']
    assert type(elapsed) in (int,float) and math.isfinite(elapsed) and elapsed>0
    assert meta['user']==user and type(meta['timeout_sec']) is int and meta['timeout_sec']==timeout
    return (directory/(name+'.stdout')).read_text(),(directory/(name+'.stderr')).read_text()

def native_records(directory, slot, fixture, expected):
    """Validate the actual source/data/toolchain command evidence, not summaries."""
    workspace={ '/app/workspace/'+p.removeprefix('environment/workspace/'):h
               for p,h in slot['core_sha256'].items() if p.startswith('environment/workspace/') }
    data={p:h for p,h in workspace.items() if '/data/' in p}
    assert workspace and data
    assert expected['pom.xml']==workspace['/app/workspace/pom.xml']
    assert '<flink.version>1.18.0</flink.version>' in (fixture/'workspace/pom.xml').read_text()
    source_copy=directory/'positive_reconstructed_prediction/preverify-workspace'
    assert {p.relative_to(source_copy).as_posix() for p in source_copy.rglob('*') if p.is_file()}==set(expected)
    stdout,_=command_record(directory,'input_hashes','root',180);assert json.loads(stdout)==workspace
    stdout,stderr=command_record(directory,'toolchain','agent',180)
    assert 'x86_64' in stdout and '1.20.3' in stdout and '17.' in stdout+stderr
    command_record(directory,'agent_offline_synthetic_dependencies','agent',480)
    for relative,digest in expected.items():
        command_record(directory,'mkdir_'+hashlib.sha256(relative.encode()).hexdigest()[:8],'root',180)
        copied=directory/'positive_reconstructed_prediction/preverify-workspace'/relative
        assert sha(copied)==digest, 'Missing/drifted exported preverify source'
    stdout,_=command_record(directory,'reconstructed_source_hashes','root',180)
    assert json.loads(stdout)=={'/app/workspace/'+p:h for p,h in expected.items()}
    positive=directory/'positive_reconstructed_prediction';negative=directory/'negative_candidate_compile_error'
    stdout,_=command_record(positive,'candidate_build','agent',480)
    assert all(n in stdout for n in ('clusterdata/query/LongestSessionPerJob.class','clusterdata/datatypes/TaskEvent.class','clusterdata/datatypes/JobEvent.class','clusterdata/utils/AppBase.class'))
    stdout,_=command_record(positive,'data_hashes_after_positive','root',180);assert json.loads(stdout)==data
    verifier=directory/'tasks/flink-query/verifier'
    verifier_expected={'/verifier/'+p.name:sha(p) for p in verifier.iterdir() if p.is_file()};assert verifier_expected
    stdout,_=command_record(positive,'native_verifier_hashes','root',180);assert json.loads(stdout)==verifier_expected
    command_record(negative,'clear_positive_target','root',180)
    invalid=(fixture/'workspace'/JAVA).read_bytes()+b'\nTHIS_IS_AN_INTENTIONAL_CANARY_SYNTAX_ERROR;\n'
    stdout,_=command_record(negative,'negative_source_hash','root',180)
    assert json.loads(stdout)=={'/app/workspace/'+JAVA:hashlib.sha256(invalid).hexdigest()}
    stdout,_=command_record(negative,'data_hashes_after_negative','root',180);assert json.loads(stdout)==data

def resource_records(directory, report, summary, stopped):
    """Reconcile every raw event, including harmless startup waiting samples."""
    cid=report['container_id'];assert re.fullmatch(r'[0-9a-f]{64}',cid)
    events=[json.loads(line) for line in (directory/'resources.jsonl').read_text().splitlines() if line.strip()]
    assert events and summary['label_key']=='jpg.repair.run'
    fields=('memory.peak','memory.current','memory.events','cpu.stat','cpu.pressure','memory.pressure','io.pressure')
    running=[];running_events=[];peaks=[]
    for event in events:
        assert event['workspace']=='/app/workspace' and event['label_key']==summary['label_key']
        assert type(event['unix_time']) in (int,float) and math.isfinite(event['unix_time'])
        assert 'probe_error_type' not in event and 'probe_error_stage' not in event
        containers=event['containers'];assert isinstance(containers,list)
        assert type(event['matching_containers']) is int and event['matching_containers']==len(containers)<=1
        if not containers:
            assert event.get('phase')=='waiting_for_container' and event['probe_complete'] is False
            continue
        assert event['probe_complete'] is True
        c=containers[0];state=c['state'];assert c['id']==cid
        assert type(c['memory_limit']) is int and c['memory_limit']==4294967296
        assert type(c['nano_cpus']) is int and c['nano_cpus']==4000000000
        assert state['OOMKilled'] is False and state.get('Paused',False) is False and state.get('Restarting',False) is False
        assert type(state['Running']) is bool
        if not state['Running']:continue
        assert isinstance(c['stats'],dict) and c['stats']
        runtime=c['runtime'];cg=runtime['cgroup']
        assert all(isinstance(cg.get(k),str) and cg[k].strip() for k in fields)
        peak=int(cg['memory.peak']);current=int(cg['memory.current']);assert current>=0 and peak>0
        memory_events=dict(line.split() for line in cg['memory.events'].splitlines() if line.strip())
        assert 'oom' in memory_events and 'oom_kill' in memory_events
        assert all(int(v)>=0 for v in memory_events.values()) and all(int(v)==0 for k,v in memory_events.items() if k.startswith('oom'))
        cpu=dict(line.split() for line in cg['cpu.stat'].splitlines() if line.strip())
        assert 'usage_usec' in cpu and all(int(v)>=0 for v in cpu.values())
        assert all(re.search(r'(?m)^(some|full)\s+.*\btotal=\d+',cg[k]) for k in ('cpu.pressure','memory.pressure','io.pressure'))
        disk=runtime['workspace_disk'];assert disk['path']=='/app/workspace'
        assert all(type(disk[k]) is int for k in ('free','total')) and 0<=disk['free']<=disk['total'] and disk['total']>0
        running.append(c);running_events.append(event);peaks.append(peak)
    assert running and summary['running_samples']==len(running)
    assert summary['peak_memory_bytes']==max(peaks)
    assert summary['probe_errors']==summary['incomplete_running_samples']==summary['ambiguous_container_samples']==0
    assert summary['oom_killed_observed'] is summary['cgroup_oom_observed'] is False
    assert stopped['sample_unix_time']==running_events[-1]['unix_time']
    final=running_events[-1];assert final['probe_complete'] is True
    assert stopped['final_live_containers']==sum(c['state']['Running'] for c in final['containers'])==1
    return {'raw_events':len(events),'running_samples':len(running),'container_id':cid,'peak_memory_bytes':max(peaks),'final_live_sample_unix_time':final['unix_time']}


def certificate():
    controller=safe(ROOT/'scripts/run_generalization_xhigh.py');planfile=safe(BATCH/'plan.json')
    driver=safe(ROOT/DRIVER_REL);reviewfile=safe(ROOT/REVIEW_REL)
    assert sha(controller)==EXECUTION_SHA and sha(planfile)==PLAN_SHA
    assert sha(driver)==DRIVER_SHA and sha(reviewfile)==REVIEW_SHA
    review=load(reviewfile);assert review['review_complete'] is review['code_ready'] is True and review['blocking_findings']==[]
    assert review['reviewed_helper_sha256']==DRIVER_SHA
    assert sha(ROOT/'scripts/generalization_resources.py')==RESOURCES_SHA
    assert sha(ROOT/'scripts/check_generalization_xhigh_runtime.py')==CHECKER_SHA
    canonical=safe(BATCH/'RUNTIME_CANARY_flink-query.json');record=load(canonical)
    assert record['schema']=='flink-native-canary-canonical-v2' and record['task']=='flink-query'
    assert record['passed'] is True and type(record['model_calls']) is int and record['model_calls']==0
    assert record['formal_test_run'] is record['ready_for_formal_execution'] is record['formal_execution_or_upload_approved'] is False
    directory=safe(Path(record['directory']),BATCH/'runtime_canaries/flink-query')
    relative=directory.relative_to(BATCH/'runtime_canaries/flink-query')
    assert len(relative.parts)==1 and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}',relative.name)
    reportfile=safe(Path(record['report_file']),directory);assert reportfile==directory/'REPORT.json'
    assert sha(reportfile)==record['report_sha256'];report=load(reportfile)
    assert report['task']=='flink-query' and report['directory']==str(directory)
    assert all(record.get(k)==v for k,v in report.items()), 'Canonical must preserve original report fields'
    for key in ('passed','native_controls_passed','cleanup_passed','resource_gates_passed','resource_stop_gate_passed',
                'native_stop_and_retention_passed','protected_inputs_unchanged','positive_phase_preserved_unchanged'):
        assert report[key] is True,key
    assert report['model_calls']==0 and type(report['model_calls']) is int and report['formal_test_run'] is False
    assert report['ready_for_formal_execution'] is False and not (directory/'RUN_FAILURE.json').exists()
    assert not any(k.endswith('error_type') or k=='execution_exception_type' for k in report)
    assert report['controller_sha256']==EXECUTION_SHA
    assert report['execution_helper_sha256']==report['check_script_sha256']==DRIVER_SHA
    assert report['execution_helper']==str(driver) and report['check_script_role']=='executed independent full-native helper'
    assert report['resource_collector_sha256']==RESOURCES_SHA
    assert report['referenced_runtime_checker_sha256']==CHECKER_SHA and report['referenced_runtime_checker_executed'] is False
    assert report['reconstructed_not_archived'] is report['new_canary_build_not_historical_jar'] is True
    assert sha(directory/'EXECUTION_HELPER_SOURCE.py')==DRIVER_SHA
    rawplan=load(directory/'PLAN.json');approval=load(directory/'AGENT_PREFLIGHT.json');started=load(directory/'RUN_STARTED.json')
    assert rawplan['schema']=='flink-native-control-v1' and rawplan['task']=='flink-query' and rawplan['split']=='scale'
    assert rawplan['script_sha256']==rawplan['execution_helper_sha256']==DRIVER_SHA and rawplan['execution_helper']==str(driver)
    assert rawplan['canary_directory']==str(directory) and rawplan['canonical_report_path']==str(canonical)
    assert rawplan['model_calls']==rawplan['formal_slots_consumed']==0 and rawplan['ready_for_formal_execution'] is False
    assert rawplan['native_caps']=={'cpu':4,'memory_mb':4096,'verifier_seconds':600,'native_maven_seconds':480,'native_flink_seconds_max':300}
    assert rawplan['toolchain']=={'platform':'linux/amd64','java':'17','flink_distribution':'1.20.3','pom_flink_libraries':'1.18.0'}
    assert approval['reviewed_script_sha256']==DRIVER_SHA and approval['reviewed_plan_sha256']==sha(directory/'PLAN.json')
    assert all(approval[k] is True for k in ('independent_code_review_complete','reserves_delivery_closed','per_task_runtime_execution_approved','run_start_approved'))
    assert started['execution_helper_sha256']==DRIVER_SHA and started['directory']==str(directory)
    assert started['model_calls']==0 and started['formal_test_run'] is False
    manifest=load(directory/'ARTIFACT_MANIFEST.json');file_map(directory,manifest,exact=True)
    protected=rawplan['input_snapshot']['protected_sha256']
    fixture=driver.parent/'flink_canary_fixture_reconstructed_from_trace';provenance=load(fixture/'PROVENANCE.json')
    protected_names=next(ast.literal_eval(n.value) for n in ast.parse(driver.read_text()).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='PROTECTED' for t in n.targets))
    expected_protected=set(protected_names)|{str((fixture/'PROVENANCE.json').relative_to(ROOT))}
    expected_protected.update(str((fixture/r).relative_to(ROOT)) for r in provenance['files'])
    frozen=BATCH/'frozen/flink-query';frozen_files=[p for p in frozen.rglob('*') if p.is_file()];assert frozen_files
    expected_protected.update(str(p.relative_to(ROOT)) for p in frozen_files)
    assert set(protected)==expected_protected, 'Incomplete native/fixture/frozen source snapshot'
    assert protected['scripts/run_generalization_xhigh.py']==EXECUTION_SHA
    assert protected[str(planfile.relative_to(ROOT))]==PLAN_SHA
    file_map(ROOT,protected)
    plan=load(planfile);slots=plan['tasks']['flink-query']['slots'];assert slots==rawplan['input_snapshot']['slot_manifests']
    assert len(slots)==9 and {(s['split'],s['trial']) for s in slots}=={(g,t) for g in ('scale','stages','combined') for t in (1,2,3)}
    for slot in slots:
        taskpath=safe(Path(slot['task_path']))
        assert not any(p.is_symlink() for p in taskpath.rglob('*'))
        assert {p.relative_to(taskpath).as_posix() for p in taskpath.rglob('*') if p.is_file()}==set(slot['prepared_sha256'])
        file_map(taskpath,slot['prepared_sha256']);file_map(taskpath,slot['core_sha256'])
    slot=next(s for s in slots if s['split']=='scale' and s['trial']==1);assert slot==rawplan['slot_source']
    copied=directory/'tasks/flink-query'
    assert {p.relative_to(copied).as_posix() for p in copied.rglob('*') if p.is_file()}==set(slot['prepared_sha256'])
    for rel,digest in slot['prepared_sha256'].items():
        p=safe(copied/rel,copied)
        if rel=='environment/docker-compose.yaml':
            original=(Path(slot['task_path'])/rel).read_text();actual=p.read_text()
            assert original.count(slot['label'])==1
            prefix,suffix=original.split(slot['label']);assert actual.startswith(prefix) and actual.endswith(suffix)
            newlabel=actual[len(prefix):len(actual)-len(suffix)] if suffix else actual[len(prefix):]
            assert re.fullmatch(r'nonmodel-flink-full-[0-9a-f]{12}',newlabel)
        else:assert sha(p)==digest
    assert provenance['reconstructed_not_archived'] is provenance['not_an_original_exported_workspace'] is True
    expected={p.removeprefix('workspace/'):v['sha256'] for p,v in provenance['files'].items() if p.startswith('workspace/')}
    native_records(directory,slot,fixture,expected)
    gates=pure_gates(driver);negative_counts={}
    for phase,key,positive in [('positive_reconstructed_prediction','positive',True),('negative_candidate_compile_error','negative',False)]:
        out=directory/phase;returned=load(out/'NATIVE_VERIFY_RETURN.json');accuracy=load(out/'verifier/accuracy.json')
        assert returned['verifier_error'] is None
        assert type(returned['elapsed_seconds']) in (int,float) and math.isfinite(returned['elapsed_seconds']) and returned['elapsed_seconds']>0
        assert type(returned['rewards']['reward']) in (int,float)
        assert float((out/'verifier/reward.txt').read_text())==returned['rewards']['reward']
        assert not (out/'verifier/evaluation_error.json').exists()
        if positive:
            checked=gates['positive_gate'](returned['rewards'],None,accuracy,out/'verifier/actual-flink.txt',fixture/'historical-actual-flink.txt')
            export_expected=expected
        else:
            checked=gates['negative_gate'](returned['rewards'],None,accuracy,load(out/'verifier/ctrf.json'),(out/'verifier/maven.stdout').read_text(),(out/'verifier/maven.stderr').read_text())
            assert not (out/'verifier/actual-flink.txt').exists()
            invalid=(fixture/'workspace'/JAVA).read_bytes()+b'\nTHIS_IS_AN_INTENTIONAL_CANARY_SYNTAX_ERROR;\n'
            assert (out/'invalid-LongestSessionPerJob.java').read_bytes()==invalid
            export_expected={**expected,JAVA:hashlib.sha256(invalid).hexdigest()}
            negative_counts={k:accuracy.get(k) for k in ('correct_items','total_items')}
        value=report['phases'][key];assert all(value.get(k)==v for k,v in checked.items())
        assert load(out/'PHASE_PASSED.json')==value
        exported=load(out/'OUTPUT_EXPORT.json');archive=out/'actual-output.tar.gz'
        assert exported['passed'] is True and exported['sha256']==sha(archive) and exported['bytes']==archive.stat().st_size
        assert exported['timing']=='after agent exit, before verifier hardening'
        inspected=gates['inspect_export'](archive,export_expected,positive);assert inspected==value['preverify_export']
        if positive:
            jarsha=sha(out/'preverify-new-canary.jar');assert inspected['file_sha256'][JAR]==jarsha
            jars=value['new_jar_provenance'];assert jars['preverify']['sha256']==jarsha
            assert jars['postverify']['sha256']==sha(out/'native-verifier-built.jar') and jars['historical_jar_archived'] is False
            with zipfile.ZipFile(out/'preverify-new-canary.jar') as jar:
                assert all(name in jar.namelist() for name in ('clusterdata/query/LongestSessionPerJob.class','clusterdata/datatypes/TaskEvent.class','clusterdata/datatypes/JobEvent.class','clusterdata/utils/AppBase.class'))
    resources=load(directory/'resource_summary.json');stop=load(directory/'RESOURCE_STOP.json')
    assert resources==report['resources'] and resources['workspace']=='/app/workspace'
    peak=resources['peak_memory_bytes'];assert type(peak) in (int,float) and math.isfinite(peak) and peak>0
    assert resources['running_samples']>0 and resources['probe_errors']==resources['incomplete_running_samples']==resources['ambiguous_container_samples']==0
    assert all(resources[k] is True for k in ('peak_telemetry_present','required_cgroup_fields_present','resource_gates_passed'))
    assert resources['oom_killed_observed'] is resources['cgroup_oom_observed'] is False
    raw_resources=resource_records(directory,report,resources,stop)
    assert stop['background_thread_stopped_before_container_stop'] is stop['final_live_probe_complete'] is True and stop['final_live_containers']==1
    image=report['image'];state=report['stopped_retained_container']
    assert image['architecture']=='amd64' and image['os']=='linux' and image['id'] and image['layers']
    assert state['running'] is state['oom_killed'] is False and state['status']=='exited' and state['image']==image['id']
    return {'schema':'existing-Flink-full-native-canary-same-source-certificate-v1','created_at':datetime.now(timezone.utc).isoformat(),
        'task':'flink-query','canary_reusable':True,'formal_execution_approved':False,'new_model_calls':0,'new_docker_or_native_or_canary_runs':0,
        'original_canary_was_actually_executed':True,'original_canary_model_calls':0,'execution_controller_sha256':EXECUTION_SHA,
        'validation_controller_sha256':sha(controller),'original_execution_plan_sha256':PLAN_SHA,'current_plan_sha256_at_validation':sha(planfile),
        'same_controller_and_plan_source':True,'original_report_sha256':sha(canonical),'original_native_REPORT_sha256':sha(reportfile),
        'checker_sha256':DRIVER_SHA,'executed_full_native_helper_sha256':DRIVER_SHA,'referenced_runtime_checker_sha256':CHECKER_SHA,
        'resource_collector_sha256':RESOURCES_SHA,'previous_independent_review_sha256':REVIEW_SHA,'script_sha256':sha(Path(__file__)),
        'canary_directory':str(directory.relative_to(BATCH)),'canary_source_files_sha256':manifest,
        'original_positive_reward':1917/2648,'original_positive_correct_items':1917,'original_positive_total_items':2648,
        'original_negative_reward':0.0,'original_negative_correct_items':negative_counts['correct_items'],'original_negative_total_items':negative_counts['total_items'],
        'native_command_source_records_verified':True,'raw_resource_reconciliation':raw_resources,
        'resource_gates_passed':True,'stop_and_export_gates_passed':True,'frozen_agent_x86_exact171_install_proved':False,
        'root_cause_fixed':False,'scope':'Existing actual Flink oracle/no-skill positive/negative full-native controls only; certificate itself performs no new execution.',
        'not_covered':['Genuine x86 exact171 frozen-agent installation remains a separate formal prerequisite','Paid-model/transport/long-wait readiness','Historical ARM/JAR/image binary identity','Independent formal task preflight/publication approval']}

def main():
    p=argparse.ArgumentParser();p.add_argument('--verify-approved',action='store_true');p.add_argument('--output',type=Path);a=p.parse_args()
    if not a.verify_approved:
        print(json.dumps({'dry_run':True,'new_model_calls':0,'new_docker_or_native_or_canary_runs':0,'certificate_written':False}));return
    assert a.output is not None;out=safe(a.output,BATCH/'startup_checks');assert not out.exists()
    result=certificate()
    fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps({'canary_reusable':True,'formal_execution_approved':False,'certificate_sha256':sha(out)}))
if __name__=='__main__':main()
