"""One reviewed PR142 NativeV2 slot per invocation. No automatic retries."""
import argparse, base64, dataclasses, fcntl, hashlib, importlib.util, json, os, shutil, sys, time
from pathlib import Path
# NativeV2 forbids a CA override. Only this process and child inherit default verified TLS.
os.environ.pop("SSL_CERT_FILE",None)
if not __debug__: raise RuntimeError("Assertions required")
BATCH=Path(__file__).resolve().parent
ROOT=BATCH.parents[1]
OLD=ROOT/'experiments/gpt52-generalization-xhigh-20261219'
CTRL=ROOT/'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/formal-native-responses-v2-dto-checker-controller-candidate/run_generalization_native_responses_candidate.py'
RELAY=ROOT/'experiments/flink-pr142-remediation-20261225/resume20270101/tunnel.py'
TASK='flink-query'
GUARD=BATCH/'guard.py'
PLAN=BATCH/'plan.json'
def read(p): return json.loads(p.read_bytes())
def save(p, data):
    with p.open('x') as f: json.dump(data,f,indent=2)
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert sha(CTRL)=='4d59e194774e86d17eb0329bad024e69927719605146ac2654ada97eb865feee'
assert sha(OLD/'plan.json')=='27a63d5e672b95eb15bf52de59eccf213ce1042f0ca9320f376ae29345c09ad9'
assert sha(GUARD)=='ad7bc05017f7e41bfc3d6048fb264502cb21dc9c47747c144c526de60c2b4571'
spec=importlib.util.spec_from_file_location('c4',CTRL)
c=importlib.util.module_from_spec(spec)
sys.modules['c4']=c
spec.loader.exec_module(c)
orig=read(OLD/'plan.json')
manifest=c.validate_infrastructure_plan(orig)
c._load_execution_dependencies()
c.BATCH=BATCH
from c4 import (now, skill_hash, runpath, write_json, apply_gpt52_gateway_timeout,
 install_gpt52_gateway_connection_policy, log_observer, sse_observer, ResourceRecorder,
 EvidencePlanes, InputGate, new_executor, formal_route_evidence, formal_sse_route_evidence,
 safe_exception,native_callback_gate,sse_terminal_evidence,frozen_install_terminal_gate,
 resource_gates_passed,TIMEOUT_SECONDS)
SOURCE_FILES={**c.SOURCE_FILES,'base_controller_sha256':str(CTRL.relative_to(ROOT)),
 'controller_sha256':str(Path(__file__).resolve().relative_to(ROOT)),
 'launcher_sha256':str(GUARD.relative_to(ROOT)), 'relay_sha256':str(RELAY.relative_to(ROOT)),
 'offline_replay_sha256':str((BATCH/'offline/GUARD_REPLAY.json').relative_to(ROOT))}
def hashes(d):
    assert d.is_dir() and not d.is_symlink() and not any(p.is_symlink() for p in d.rglob('*'))
    return {str(p.relative_to(d)):sha(p) for p in sorted(d.rglob('*')) if p.is_file()}
# Keep the signed original host sources as baseline. Bind three reviewed copies for this epoch.
replay=BATCH/'offline/HEARTBEAT_REPLAY.json'
assert read(replay)['passed']
baseline_components=c.NATIVE_COMPONENTS
c.NATIVE_COMPONENTS={**baseline_components}
for role in ('parent','post','bundle'):
    f=BATCH/'heartbeat'/Path(baseline_components[role]['file']).name
    assert sha(f)==read(replay)['files'][f.name]
    if role=='bundle':
        corrected=BATCH/'offline'/f.name
        assert corrected.read_bytes()==f.read_bytes().replace(b'resolve().parents[6]',b'resolve().parents[3]')
        f=corrected
    c.NATIVE_COMPONENTS[role]={'file':str(f.relative_to(ROOT)), 'sha256':sha(f)}
    SOURCE_FILES['native_responses_'+role+'_sha256']=str(f.relative_to(ROOT))
SOURCE_FILES['heartbeat_replay_sha256']=str(replay.relative_to(ROOT))
def transport_check(p):
    assert p['native_responses_transport']==c.sse_transport_contract()
    assert p['native_responses_transport']['components']==c.NATIVE_COMPONENTS
    for role,info in c.NATIVE_COMPONENTS.items():
        assert sha(c.checked_public_file(ROOT/info['file']))==info['sha256']==p['native_responses_'+role+'_sha256']
    expected=orig['native_responses_host_sources'].copy()
    assert expected.pop(baseline_components['post']['file'])==baseline_components['post']['sha256']
    expected[c.NATIVE_COMPONENTS['post']['file']]=c.NATIVE_COMPONENTS['post']['sha256']
    assert expected==p['native_responses_host_sources'] and len(expected)==102
    for name in ('native_responses_host_versions','native_responses_source_manifest','native_responses_v2_runtime_review'):
        assert p[name]==orig[name]
    assert p['heartbeat_revision']['baseline_controller']==sha(CTRL)
def sse_observer(out, logger):
    plan=read(PLAN)
    transport_check(plan)
    from benchflow.providers import litellm_runtime, litellm_logging
    parent=c.load_native_component('parent')
    components={role:{'file':ROOT/c.NATIVE_COMPONENTS[role]['file'],'sha256':c.NATIVE_COMPONENTS[role]['sha256']} for role in ('capture','post','plane')}
    return parent.NativeResponsesRuntime(components=components, public_root=out/'gateway-native-responses',
        private_root=ROOT/'.local/native-responses-formal-vault'/BATCH.name/out.relative_to(BATCH),
        expected_proxy=plan['network_environment']['host_proxy']).install(litellm_runtime,litellm_logging,logger)
def check():
    p=read(PLAN)
    for k,v in SOURCE_FILES.items(): assert p[k]==sha(ROOT/v),k
    c.validate_backend_route(p)
    transport_check(p)
    net=p['network_environment']
    rt=ROOT/'.local/tatu-network/runtime.json'
    assert sha(rt)==net['runtime_sha256']
    assert read(rt)['proxy_url']==net['host_proxy']=='http://127.0.0.1:64459'
    assert read(rt)['target_tls_verification_enabled'] is True
    assert not set('DISABLE_AIOHTTP_TRUST_ENV SSL_CERT_FILE SSL_CERT_DIR SSLKEYLOGFILE REQUESTS_CA_BUNDLE CURL_CA_BUNDLE PYTHONHTTPSVERIFY'.split()).intersection(os.environ)
    assert p['parent_iteration_limit']==60 and p['reasoning_effort']=='xhigh'
    assert p['text_only_retry_limit']==1 and p['concurrency']==1
    assert p['tasks'][TASK]['frozen_skill_sha256']==skill_hash(BATCH/'frozen'/TASK/'skills')==orig['tasks'][TASK]['frozen_skill_sha256']
    slots=p['tasks'][TASK]['slots']
    assert [(s['split'],s['trial']) for s in slots]==[(g,i) for g in ('scale','stages','combined') for i in range(1,4)]
    for s,old in zip(slots,orig['tasks'][TASK]['slots']):
        assert hashes(Path(s['task_path']))==s['prepared_sha256']
        assert s['core_sha256']==old['core_sha256']
        assert {k for k in s['prepared_sha256'] if s['prepared_sha256'][k]!=old['prepared_sha256'][k]}=={'environment/docker-compose.yaml'}
    return p
def arm():
    from benchflow.agents import registry as r
    old=r.AGENT_INSTALLERS['openhands']
    enc=base64.b64encode(r._OPENHANDS_BENCHMARK_ADAPTER.encode()).decode()
    assert old.count(enc)==1 and old==r.AGENTS['openhands'].install_cmd
    cmd=old.replace(enc,base64.b64encode(GUARD.read_bytes()).decode())
    cmd+=f" && echo '{sha(GUARD)}  /opt/benchflow/bin/openhands-benchmark-executor' | sha256sum -c -"
    r.AGENT_INSTALLERS['openhands']=cmd
    r.AGENTS['openhands']=dataclasses.replace(r.AGENTS['openhands'],install_cmd=cmd)
    c._FROZEN_AGENT_INSTALL=c.FrozenAgentInstall(manifest)
    c._FROZEN_AGENT_INSTALL.install()
def configure_env():
    p=check()
    arm()
    route=c.load_aihub_component('route.py')
    c._base_configure_env()
    assert route.apply_gpt52_aihubmix_route(approved=True,requested_model='ai360/gpt-5.2')['applied']
    assert c.apply_tatu_proxy()['enabled']
    apply_gpt52_gateway_timeout()
    install_gpt52_gateway_connection_policy()
    return p['network_environment']
def capture_meta(out):
    from benchflow.acp import runtime
    import functools
    def wrap(fn):
        @functools.wraps(fn)
        async def observed(*args,**kw):
            result=await fn(*args,**kw)
            data=result.field_meta['benchmark_executor']
            save(out/'ACP_RETURN.json',data)
            return result
        return observed
    for name in ('_prompt_with_idle_watchdog','_prompt_with_wall_clock_budget'):
        setattr(runtime,name,wrap(getattr(runtime,name)))
def assert_execution_approval(args,p):
    approval=read(BATCH/'AGENT_PREFLIGHT.json')
    assert approval['approved'] is True and approval['plan_sha256']==sha(PLAN) and approval['controller_sha256']==sha(__file__)
    assert p==check()
    assert read(ROOT/'experiments/flink-pr142-remediation-20261225/status.json')['phase']!='running'
    probe=read(sorted(BATCH.glob('probe-*.json'))[-1])
    prior=BATCH/'before-a05/plan.json'
    assert sha(prior)==p['live_probe_plan_sha256']=='1d1bc625ff30684a8330f97c388dd277f33cb4b61d4b55297a3b74aba4def1cb'
    assert sha(sorted(BATCH.glob('probe-*.json'))[-1])==p['live_probe_sha256']
    assert all(p[k]==read(prior)[k] for k in ('network_environment','provider_route','reasoning_effort','model'))
    assert {**p['native_responses_transport'],'components':baseline_components}==read(prior)['native_responses_transport']
    assert probe['tls_verify'] and probe['url']==c.AIHUB_BASE_URL+'/responses'
    assert probe['passed'] and probe['plan_sha256']==sha(prior) and [r['status'] for r in probe['calls']]==[200,200]
    assert (ROOT/'.env').stat().st_mtime_ns==probe['env_mtime_ns']
    slots=p['tasks'][TASK]['slots']
    for s in slots:
        out=Path(s['output_path'])
        if (s['split'],s['trial'])==(args.split,args.trial):
            assert not out.exists() and not any(Path(s['cache']).iterdir())
            return
        review=read(out/'INDEPENDENT_REVIEW.json')
        assert review['accepted'] is True and review['rollout_id']==read(out/'method_result.json')['rollout_id']
        assert review['method_result_sha256']==sha(out/'method_result.json')
        env=read(out/'ENVIRONMENT_ACCEPTANCE.json')
        if s['label']=='flink-nv2-scale-r01-a06':
            assert env['failure_classes']==['native_Responses_terminal_evidence_invalid']
            assert sha(out/'POSTHOC_TRANSPORT_GATE.json')==p['posthoc_first']['report_sha256']
            posthoc=read(out/'POSTHOC_TRANSPORT_GATE.json')
            assert posthoc['original_method_result_sha256']==review['method_result_sha256']
            assert posthoc['passed'] and len(posthoc['requests'])==60
            assert sha(out/'EXECUTION_PLAN.json')==p['posthoc_first']['plan_sha256']
        elif s['label'] in p.get('verifier_recoveries',{}):
            bound=p['verifier_recoveries'][s['label']]
            for name,digest in bound.items(): assert sha(out/name)==digest
            assert env['failure_classes']==['native_execution_incomplete']
            assert read(out/'NATIVE_RESPONSES_TRANSPORT_GATE.json')['passed']
            assert read(out/'INDEPENDENT_VERIFIER_REVIEW.json')['accepted']
            assert review['native_reward']==read(out/'VERIFIER_RECOVERY.json')['reward']
        else:
            assert env['passed']
        assert read(out/'ACP_RETURN.json')['experimental_text_only_retry_limit']==1
    raise ValueError('unknown slot')

def worker(args):
    assert args.task == "flink-query", "SSE epoch is Flink-only"
    prekey_plan = json.loads((BATCH / "plan.json").read_text())
    assert_execution_approval(args, prekey_plan)
    network = configure_env()
    if args.task == "flink-query":
        os.environ["DOCKER_DEFAULT_PLATFORM"] = "linux/amd64"
    else:
        os.environ.pop("DOCKER_DEFAULT_PLATFORM", None)
    plan = json.loads((BATCH / "plan.json").read_text())
    assert plan["controller_sha256"] == sha(__file__), "Prepared protocol code changed"
    assert plan["resource_collector_sha256"] == sha(ROOT / "scripts/generalization_resources.py"), "Resource collector changed"
    assert plan["network_helper_sha256"] == sha(ROOT / "scripts/tatu_network.py")
    assert plan["gateway_timeout_helper_sha256"] == sha(ROOT / "scripts/gpt52_gateway_timeout.py")
    assert plan["gateway_connection_policy_helper_sha256"] == sha(ROOT / "scripts/gpt52_gateway_connection_policy.py")
    assert plan["upstream_transport_timeout_seconds"] == TIMEOUT_SECONDS
    assert_execution_approval(args, plan)
    slot = next(e for e in plan["tasks"][args.task]["slots"] if e["split"] == args.split and e["trial"] == args.trial)
    task = Path(slot["task_path"])
    for rel, digest in slot["prepared_sha256"].items():
        assert sha(task / rel) == digest, rel
    bundle = BATCH / "frozen" / args.task / "skills"
    assert skill_hash(bundle) == plan["tasks"][args.task]["frozen_skill_sha256"]
    out = runpath(args.task, args.split, args.trial)
    out.mkdir(parents=True, exist_ok=False)
    capture_meta(out)
    execution_plan = (BATCH / "plan.json").read_bytes()
    assert json.loads(execution_plan) == plan, "Execution plan changed after approval"
    (out / "EXECUTION_PLAN.json").write_bytes(execution_plan)
    write_json(out / "slot.json", {**slot, "started_at": now(), "reasoning_effort": "xhigh", "parent_iteration_limit": 60,
               "upstream_transport_timeout_seconds": TIMEOUT_SECONDS})
    write_json(out / "NETWORK_ENVIRONMENT.json", network)
    apply_gpt52_gateway_timeout(evidence_path=out / "GATEWAY_TIMEOUT_CONFIG.json")
    install_gpt52_gateway_connection_policy(evidence_path=out / "GATEWAY_CONNECTION_POLICY.json")
    observer = log_observer(out, "formal-trial")
    try:
        sse = sse_observer(out, observer)
    except BaseException as primary:
        try:
            observer.uninstall()
        except BaseException as cleanup:
            primary.add_note("logger_uninstall_error_class=" + type(cleanup).__name__)
        try:
            write_json(out / "ENVIRONMENT_ACCEPTANCE.json", {"passed": False,
                "failure_classes": ["native_Responses_observer_setup_failed"], "independent_review_required": True})
        except BaseException as evidence_error:
            primary.add_note("setup_evidence_write_error_class=" + type(evidence_error).__name__)
        raise
    recorder = module = native_run = observed_run = None
    primary_error = primary_traceback = None
    result = {}
    cleanup_errors = []
    try:
        recorder = ResourceRecorder(out, slot["label"],
                                    workspace="/root" if args.task == "reserves-at-risk-calc" else "/app/workspace")
        import benchmark_executor.executor as module
        from benchflow.contracts import default_rollout_planes
        native_run = module.bf.run
        async def observed_run(config):
            assert config.reasoning_effort == "xhigh"
            config.agent_env = {**(config.agent_env or {}), "BENCHFLOW_OPENHANDS_TEXT_ONLY_RETRY_LIMIT":"1"}
            config.planes = EvidencePlanes(default_rollout_planes(), args.task, out, recorder)
            config.pre_agent_hooks = list(config.pre_agent_hooks or []) + [InputGate(slot, out)]
            return await native_run(config)
        module.bf.run = observed_run
        executor = new_executor(out / "jobs", task_id=args.task, task_root_override=task)
        assert executor.reasoning_effort == "xhigh" and executor.max_parent_iterations_per_step == 60
        rollout = hashlib.sha256(slot["label"].encode()).hexdigest()[:12] + "-" + slot["label"]
        write_json(out / "EXECUTION_RECEIPT.json", {"schema": "Flink-native-Responses-run-execution-identity-v1",
            "controller_sha256": sha(__file__), "execution_plan_sha256": sha(out / "EXECUTION_PLAN.json"),
            "selected_slot_sha256": hashlib.sha256(json.dumps(slot, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
            "selected_slot": slot, "rollout_id": rollout, "source_sha256": {key: plan[key] for key in SOURCE_FILES},
            "native_responses_transport": plan["native_responses_transport"], "actual_execution_not_validation_relabel": True})
        recorder.start()
    except BaseException as primary:
        initial_cleanup_errors = []
        if module is not None and native_run is not None and module.bf.run is observed_run:
            module.bf.run = native_run
        for cleanup in ((recorder.stop,) if recorder is not None else ()) + (sse.uninstall, observer.uninstall):
            try:
                cleanup()
            except BaseException as cleanup_error:
                initial_cleanup_errors.append(type(cleanup_error).__name__)
                primary.add_note("initialization_cleanup_error_class=" + type(cleanup_error).__name__)
        try:
            write_json(out / "ENVIRONMENT_ACCEPTANCE.json", {"passed": False,
                "failure_classes": ["native_Responses_worker_initialization_failed"],
                "error_class": type(primary).__name__, "cleanup_error_classes": initial_cleanup_errors,
                "independent_review_required": True})
        except BaseException as evidence_error:
            primary.add_note("initialization_evidence_write_error_class=" + type(evidence_error).__name__)
        raise
    try:
        result = executor.run(task_id=args.task, condition="method-skill", method_id="skillopt", skill_bundle=bundle,
                              stage=f"frozen-xhigh-{args.split}-r{args.trial:02d}", rollout_id=rollout).to_dict()
        try:
            result["provider_route_evidence"] = formal_route_evidence(sse, observer, plan)
            result["sse_transport_evidence"] = formal_sse_route_evidence(sse, observer, plan)
        except Exception as route_error:
            result["provider_route_evidence"] = {"passed": False, "error_class": type(route_error).__name__}
        write_json(out / "method_result.json", result)
    except BaseException as exc:
        primary_error, primary_traceback = exc, exc.__traceback__
        write_json(out / "WORKER_EXCEPTION.json", safe_exception(exc))
    finally:
        for cleanup in (recorder.stop,):
            try:
                cleanup()
            except BaseException as exc:
                cleanup_errors.append(type(exc).__name__)
    failures = []
    if primary_error is not None:
        failures.append("worker_native_exception_" + type(primary_error).__name__)
    if cleanup_errors:
        failures.extend("cleanup_" + name for name in cleanup_errors)
    def evidence(name):
        try:
            return json.loads((out / name).read_text())
        except Exception:
            failures.append("missing_or_invalid_" + name.replace(".", "_"))
            return {}
    resource = evidence("resource_summary.json")
    stopped = evidence("RESOURCE_STOP.json")
    logs = evidence("gateway-logs/GATEWAY_LOG_RETENTION.json")
    retained = (logs.get("artifact_retention_gate") is True and logs.get("installation_purpose") == "formal-trial"
                and logs.get("retention_helper_sha256") == plan["gateway_log_retention_helper_sha256"])
    exchanges = []
    try:
        paths = list(out.glob("jobs/skillopt/*/trajectory/llm_trajectory.jsonl"))
        assert len(paths) == 1
        exchanges = [json.loads(line) for line in paths[0].read_text().splitlines() if line.strip()]
    except Exception:
        failures.append("missing_or_invalid_native_LLM_trajectory")
    callbacks = native_callback_gate(exchanges)
    sse_gate = sse_terminal_evidence(sse, observer, exchanges)
    for cleanup in (sse.uninstall, observer.uninstall):
        try:
            cleanup()
        except BaseException as exc:
            cleanup_errors.append(type(exc).__name__)
            failures.append("cleanup_" + type(exc).__name__)
    frozen = frozen_install_terminal_gate(out, plan)
    write_json(out / "SSE_TRANSPORT_GATE.json", sse_gate)
    write_json(out / "NATIVE_CALLBACK_GATE.json", callbacks)
    write_json(out / "NATIVE_RESPONSES_TRANSPORT_GATE.json", sse_gate)
    failures.extend(callbacks["failure_classes"] + frozen["failure_classes"] + sse_gate["failure_classes"])
    gates = {
        "frozen_skill_changed": skill_hash(bundle) == plan["tasks"][args.task]["frozen_skill_sha256"],
        "native_execution_incomplete": bool(result.get("execution_ok") and result.get("comparable")),
        "resource_evidence_invalid": resource_gates_passed(resource),
        "gateway_logs_not_retained": retained,
        "resource_stop_evidence_invalid": bool(stopped.get("background_thread_stopped_before_container_stop")
            and stopped.get("final_live_probe_complete") and stopped.get("final_live_containers") == 1),
        "output_export_missing": (out / "OUTPUT_EXPORT.json").exists(),
        "backend_route_evidence_invalid": result.get("provider_route_evidence", {}).get("passed") is True,
        "SSE_installation_evidence_invalid": result.get("sse_transport_evidence", {}).get("installation_identity_verified") is True,
    }
    failures.extend(name for name, passed in gates.items() if not passed)
    accepted = not failures
    write_json(out / "ENVIRONMENT_ACCEPTANCE.json", {"passed": accepted, "resources": resource,
               "gateway_logs_retained": retained, "native_callback_gate": callbacks,
               "old_Chat_prebody_installed": False, "sse_transport_gate": sse_gate, "frozen_agent_install_gate": frozen,
               "failure_classes": sorted(set(failures)), "cleanup_error_classes": cleanup_errors,
               "independent_review_required": True, "probe_errors_require_review": resource.get("probe_errors")})
    if primary_error is not None:
        raise primary_error.with_traceback(primary_traceback)
    if not accepted:
        raise RuntimeError("Formal trial needs environment review; preserve score and halt")


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('action',choices=['check','run'])
    cli.add_argument('split',nargs='?')
    cli.add_argument('trial',type=int,nargs='?')
    args=cli.parse_args()
    args.task=TASK
    with (BATCH/'.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if args.action=='check':
            p=check()
            arm()
            print('offline checked',sha(PLAN),p['tasks'][TASK]['frozen_skill_sha256'])
        if args.action=='run': worker(args)
