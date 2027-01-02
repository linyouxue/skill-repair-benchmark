"""Opt-in external one-trial monitor. Never edits or replaces C3 worker code."""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
import types

ROOT = Path(__file__).resolve().parents[4]
BATCH = ROOT/'experiments/gpt52-generalization-xhigh-20261219'
C3 = BATCH/'startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/formal-native-responses-v2-dto-checker-controller-candidate/run_generalization_native_responses_candidate.py'
CONTROLLER_SHA = '4d59e194774e86d17eb0329bad024e69927719605146ac2654ada97eb865feee'
PYTHON = ROOT/'skill-repair-benchmark/.venv/bin/python'
VALIDATOR = ROOT/'skill-repair-benchmark/.agents/skills/benchflow-experiment-review/scripts/validate_run_artifacts.py'
VALIDATOR_SHA = '3b04e627f6dc3c5bfc47825f0c7cc838f3fbf4cb8ed03afc4e42358e5c609215'


def require(ok, why):
    if not ok: raise ValueError(why)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def now():
    return datetime.now(timezone.utc).isoformat()


def write(path, value, *, exclusive=False):
    raw=json.dumps(value,ensure_ascii=False,indent=2)+'\n'
    if exclusive:
        with path.open('x') as out: out.write(raw)
    else:
        tmp=path.with_name(path.name+'.one-slot.tmp')
        with tmp.open('x') as out: out.write(raw)
        os.replace(tmp,path)


def env():
    values={k:os.environ[k] for k in ('HOME','USER','LOGNAME','TMPDIR','LANG') if k in os.environ}
    values.update(PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',
        PYTHONDONTWRITEBYTECODE='1',PYTHON_DOTENV_DISABLED='1',LITELLM_LOCAL_MODEL_COST_MAP='True',BENCHFLOW_AGENTS_SOURCE='off')
    return values


def docker(*args):
    return subprocess.run(['docker',*args],check=True,capture_output=True,text=True).stdout


def verified_prior(row):
    run=Path(row['output']);audit=read(run/'INDEPENDENT_AUDIT.json')
    plan=read(run/'EXECUTION_PLAN.json')
    slot=next(s for s in plan['tasks']['flink-query']['slots']if s['split']==row['split']and s['trial']==row['trial'])
    rid=hashlib.sha256(slot['label'].encode()).hexdigest()[:12]+'-'+slot['label']
    require(audit.get('healthy')is True and audit.get('review_complete')is True,'prior independent audit missing')
    require(audit.get('task')==audit.get('task_id')=='flink-query'and audit.get('output')==str(run)and audit.get('rollout_id')==rid and audit.get('rollout_dir')==str(run/'jobs/skillopt'/rid),'prior audit run identity')
    require((audit.get('split'),audit.get('trial'),audit.get('attempt'))==(row['split'],row['trial'],row.get('attempt',1)),'prior audit slot identity')
    receipt=read(run/'EXECUTION_RECEIPT.json')
    permitted={'b6f308f209c452449dcfa23ca4053c4ec36709aae66890ad58b582c0291dff6d',CONTROLLER_SHA}
    require(receipt.get('controller_sha256') in permitted,'prior controller outside same cohort revision')
    effective_output=receipt.get('selected_slot',{}).get('output_path',str(BATCH/'runs/flink-query'/slot['split']/f"run_{slot['trial']:02d}"))
    require(receipt.get('rollout_id')==rid and effective_output==str(run),'prior receipt run identity')
    require(receipt.get('execution_plan_sha256')==sha(run/'EXECUTION_PLAN.json')==audit.get('execution_plan_sha256'),'prior plan identity')
    require(receipt.get('controller_sha256')==plan.get('controller_sha256')==audit.get('execution_controller_sha256'),'prior audit execution identity')
    require(receipt.get('source_sha256',{}).get('controller_sha256')==receipt['controller_sha256'],'prior source controller identity')
    observed={}
    for p in run.rglob('*'):
        require(not p.is_symlink(),'prior source symlink')
        if p.is_file():observed[p.relative_to(run).as_posix()]=sha(p)
    ledger=audit.get('source_files_sha256')
    require(type(ledger)is dict and set(observed)==set(ledger)|{'INDEPENDENT_AUDIT.json'} and all(observed[k]==v for k,v in ledger.items()),'prior complete native ledger')


def select(plan, state, identity):
    require(state['active']==0 and not any(r['status']=='running' for r in state['trials']),'existing live slot')
    rows=[r for r in state['trials'] if r['task']=='flink-query']
    pending=next((r for r in rows if r['status']=='pending'),None)
    require(pending is not None,'no pending slot')
    require([pending['split'],pending['trial'],pending.get('attempt',1)]==identity,'only first pending slot')
    for r in rows[:rows.index(pending)]:
        require(r['status']=='completed_pending_independent_audit','prior unresolved slot')
        verified_prior(r)
    slots=plan['tasks']['flink-query']['slots']
    slot=next(s for s in slots if s['split']==pending['split'] and s['trial']==pending['trial'])
    require(slot.get('attempt',1)==identity[2] and not Path(slot['output_path'] if 'output_path'in slot else pending['output']).exists(),'slot already used')
    return pending,slot


def execute(authority_path):
    a=read(authority_path)
    require(a.get('root_approved') is True and a.get('mode')=='one-trial-monitor','root scope')
    require(a['monitor_sha256']==sha(Path(__file__)) and sha(C3)==a['controller_sha256']==CONTROLLER_SHA,'source pins')
    require(sha(VALIDATOR)==VALIDATOR_SHA,'validator changed')
    expiry=datetime.fromisoformat(a['expires_at'])
    require(expiry.tzinfo is not None and 0<(expiry-datetime.now(timezone.utc)).total_seconds()<=1800,'start authority expired')
    require(re.fullmatch('[a-f0-9]{32}',a['nonce']) is not None,'nonce')
    require(sha(BATCH/'plan.json')==a['plan_sha256'] and sha(BATCH/'PROVIDER_PREFLIGHT.json')==a['provider_sha256'] and sha(BATCH/'AGENT_PREFLIGHT_flink-query.json')==a['preflight_sha256'],'controls changed')
    capacity=Path(a['capacity_result_file']);require(sha(capacity)==a['capacity_result_sha256'],'capacity proof changed')
    cap=read(capacity);require(cap.get('passed') is True and cap.get('mode')=='capacity','actual one-bridge proof required')
    require(sorted(docker('network','ls','-q','--no-trunc').split())==cap['baseline_network_ids'],'baseline network inventory changed')
    require(not docker('ps','-q').strip(),'running Docker container')
    info=json.loads(docker('info','--format','{"cpus":{{.NCPU}},"memory_bytes":{{.MemTotal}}}'))
    require(info['cpus']>=4 and info['memory_bytes']>=6*1024**3,'host resource capacity')
    require(shutil.disk_usage(BATCH).free>15*1024**3,'host disk capacity')
    plan=read(BATCH/'plan.json');state=read(BATCH/'status.json');row,slot=select(plan,state,a['slot'])
    module=types.ModuleType('unchanged_C3_worker_controller');module.__file__=str(C3)
    exec(compile(C3.read_bytes(),str(C3),'exec'),module.__dict__)
    module.assert_execution_approval('flink-query',plan)
    require(read(BATCH/'PUBLICATION_VERIFIED_reserves-at-risk-calc.json').get('remote_files_verified') is True,'prior task publication')
    execution=Path(__file__).parent/'executions'/a['nonce'];execution.mkdir(parents=True,exist_ok=False)
    # Atomic claim before any worker/credential/model process; no replay.
    write(execution/'AUTHORITY_CONSUMED.json',{'authority_file':str(authority_path),'authority_sha256':sha(authority_path),'claimed_at':now(),'monitor_pid':os.getpid()},exclusive=True)
    suffix='-a%02d'%slot['attempt'] if slot.get('attempt',1)>1 else ''
    log=BATCH/('flink-query-%s-r%02d%s.log'%(slot['split'],slot['trial'],suffix))
    argv=[str(PYTHON),str(C3),'--worker','--task','flink-query','--split',slot['split'],'--trial',str(slot['trial'])]
    # Reserve before spawn. An observation/write failure must never make an
    # already-started worker look like an unused pending slot.
    row.update(status='starting',pid=None,started_at=now(),log=str(log))
    state.update(active=1,phase='starting_one_slot',updated_at=now())
    write(BATCH/'status.json',state)
    try:
        with log.open('ab') as handle:
            child=subprocess.Popen(argv,cwd=ROOT,env=env(),stdout=handle,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True)
    except BaseException as exc:
        row.update(status='needs_review',launch_error_class=type(exc).__name__)
        state.update(active=0,phase='needs_review',updated_at=now());write(BATCH/'status.json',state)
        raise
    print(json.dumps({'started_worker_pid':child.pid,'slot':a['slot'],'automatic_next_trial':False}),flush=True)
    provenance={'schema':'external-one-slot-monitor-execution-v1','monitor_source':str(Path(__file__)),'monitor_sha256':sha(Path(__file__)),'monitor_pid':os.getpid(),'actual_entrypoint':'External monitor invokes unchanged C3 --worker CLI; C3 supervise was not invoked','worker_pid':child.pid,'worker_controller_sha256':CONTROLLER_SHA,'worker_argv':argv,'plan_sha256':a['plan_sha256'],'provider_sha256':a['provider_sha256'],'preflight_sha256':a['preflight_sha256'],'capacity_result_sha256':a['capacity_result_sha256'],'slot':a['slot'],'started_at':now(),'automatic_next_trial':False,'signals_sent':0}
    write(execution/'EXECUTION.json',provenance,exclusive=True)
    row.update(status='running',pid=child.pid,started_at=now(),log=str(log))
    state.update(active=1,phase='running_one_slot',updated_at=now())
    write(BATCH/'status.json',state)
    while child.poll() is None:
        module.refresh(row);state['updated_at']=now();write(BATCH/'status.json',state);time.sleep(20)
    module.refresh(row);row.update(exit_code=child.returncode,ended_at=now());out=Path(row['output'])
    result=read(out/'method_result.json') if (out/'method_result.json').exists() else {}
    row['result']={k:result.get(k) for k in ('reward','agent_iterations','provider_requests','execution_ok','comparable','termination_reason')}
    gate=subprocess.run([str(PYTHON),str(VALIDATOR),str(out/'jobs'),'--json'],capture_output=True,text=True,env=env())
    try: report=json.loads(gate.stdout) if gate.stdout.strip() else None
    except ValueError: report=None
    gate_record={'exit_code':gate.returncode,'report':report}
    if out.is_dir():write(out/'ARTIFACT_GATE.json',gate_record)
    environment=read(out/'ENVIRONMENT_ACCEPTANCE.json') if (out/'ENVIRONMENT_ACCEPTANCE.json').exists() else {}
    ok=child.returncode==0 and gate.returncode==0 and report is not None and row.get('actual_xhigh_verified') is True and environment.get('passed') is True
    row['status']='completed_pending_independent_audit' if ok else 'needs_review'
    state.update(active=0,phase='one_slot_finished_requires_audit_and_empty_network_drain' if ok else 'needs_review',updated_at=now(),completed=sum(r['status']=='completed_pending_independent_audit' for r in state['trials']))
    write(BATCH/'status.json',state)
    provenance.update(ended_at=now(),worker_exit_code=child.returncode,native_artifact_gate_exit_code=gate.returncode,environment_passed=environment.get('passed') is True,healthy_pending_independent_audit=ok)
    write(execution/'TERMINAL.json',provenance,exclusive=True)
    if out.is_dir():write(out/'OUTER_MONITOR_EXECUTION.json',provenance,exclusive=True)
    print(json.dumps({'worker_exit_code':child.returncode,'pending_independent_audit':ok,'automatic_next_trial':False}),flush=True)
    return 0 if ok else 1


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--execute',action='store_true');parser.add_argument('--authority',type=Path);args=parser.parse_args(argv)
    if not args.execute:
        print(json.dumps({'dry_run':True,'file_or_environment_reads':False,'process_or_model_calls':0}));return 0
    require(args.authority is not None,'explicit authority required')
    with (BATCH/'supervisor.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        return execute(args.authority)


if __name__=='__main__':raise SystemExit(main())
