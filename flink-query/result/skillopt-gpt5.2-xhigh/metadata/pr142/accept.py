from pathlib import Path
import json,sys,hashlib,datetime,subprocess
if not __debug__:raise RuntimeError('checks required')
b=Path(__file__).parent.resolve()
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
idx=int(sys.argv[1])-1
assert 0<=idx<9
p=read(b/'plan.json')
approval=read(b/'AGENT_PREFLIGHT.json')
assert approval['approved'] and approval['plan_sha256']==sha(b/'plan.json')
slots=p['tasks']['flink-query']['slots']
s=slots[idx]
d=Path(s['output_path'])
m=read(d/'method_result.json')
j=d/'jobs'/'skillopt'/m['rollout_id']
a=read(d/'INDEPENDENT_BEHAVIOR.json')
assert a['behavior_accepted'] and a['rollout_id']==m['rollout_id'] and a['method_result_sha256']==sha(d/'method_result.json')
recovered=s['label'] in p.get('verifier_recoveries',{})
reward=m['reward']
vdir=j/'verifier'
if recovered:
    from recover_check import validated
    receipt,vdir=validated(d)
    for name,h in p['verifier_recoveries'][s['label']].items():assert sha(d/name)==h
    assert read(d/'INDEPENDENT_VERIFIER_REVIEW.json')['accepted']
    reward=receipt['reward']
else:assert m['execution_ok'] and m['comparable'] and m['skill_exposure_verified']
for f,h in a.get('original_local_evidence_sha256',{}).items():assert sha(j/f)==h,f
validator=b.parents[1]/'skill-repair-benchmark/.agents/skills/benchflow-experiment-review/scripts/validate_run_artifacts.py'
v=json.loads(subprocess.run([sys.executable,str(validator),str(j),'--json'],capture_output=True).stdout)
if recovered:
    assert not v['healthy'] and v['rollouts'][0]['issues']==['missing verifier reward/score']
    assert read(d/'RECOVERY_VALIDATION.json')['derived_copy_healthy']
else:assert v['healthy']
assert read(vdir/'accuracy.json')['score']==reward
assert sha(d/'actual-output.tar.gz')==read(d/'OUTPUT_EXPORT.json')['sha256']
assert read(d/'NATIVE_CALLBACK_GATE.json')['passed'] and read(d/'INPUT_GATE.json')['passed']
acp=read(d/'ACP_RETURN.json')
assert acp['iterations_used']==m['agent_iterations']<=60 and acp['max_iterations']==60 and acp['experimental_text_only_retry_limit']==1
assert read(j/'agent/FROZEN_AGENT_INSTALL.json')['passed']
assert 'openhands-benchmark-executor: OK' in (j/'agent/install-stdout.txt').read_text()
env=read(d/'ENVIRONMENT_ACCEPTANCE.json')
if idx==0:
    gate=d/'POSTHOC_TRANSPORT_GATE.json'
    assert sha(gate)==p['posthoc_first']['report_sha256']
    assert env['failure_classes']==['native_Responses_terminal_evidence_invalid']
    assert sha(d/'EXECUTION_PLAN.json')==p['posthoc_first']['plan_sha256']
elif recovered:
    gate=d/'NATIVE_RESPONSES_TRANSPORT_GATE.json'
    assert env['failure_classes']==['native_execution_incomplete']
    assert sha(d/'EXECUTION_PLAN.json')==p['verifier_recoveries'][s['label']]['EXECUTION_PLAN.json']
    assert sha(d/'INDEPENDENT_VERIFIER_REVIEW.json')==p['verifier_recoveries'][s['label']]['INDEPENDENT_VERIFIER_REVIEW.json']
else:
    gate=d/'NATIVE_RESPONSES_TRANSPORT_GATE.json'
    assert env['passed'] and sha(d/'EXECUTION_PLAN.json')==sha(b/'plan.json')
assert read(gate)['passed'] and len(read(gate)['requests'])==m['provider_requests']
for prior in slots[:idx]:assert read(Path(prior['output_path'])/'INDEPENDENT_REVIEW.json')['accepted']
out=dict(accepted=True,rollout_id=m['rollout_id'],method_result_sha256=sha(d/'method_result.json'),
    behavior_review='INDEPENDENT_BEHAVIOR.json',behavior_review_sha256=sha(d/'INDEPENDENT_BEHAVIOR.json'),
    reviewed_gate=gate.name,gate_sha256=sha(gate),original_environment_gate_passed=env['passed'],
    accepted_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),independent_preflight_sha256=sha(b/'AGENT_PREFLIGHT.json'),
    validator_healthy=v['healthy'],verifier_recovered=recovered,original_reward=m['reward'],action='retain first healthy execution without score selection',native_reward=reward)
with (d/'INDEPENDENT_REVIEW.json').open('x') as file:json.dump(out,file,indent=2)
print(out)
