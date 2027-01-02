"""Read-only evidence reconciliation, no calls or credentials."""
import json, hashlib, lzma, collections, tarfile, datetime
from pathlib import Path
b=Path(__file__).resolve().parent
root=b.parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def rows(f):
    with (f.open('rb') if f.exists() else lzma.open(str(f)+'.xz','rb')) as h:
        for l in h:
            if l.strip():yield json.loads(l)
plan=load(b/'plan.json')
hist=root/'upload/skillopt-flink-xhigh-20261220/flink-query/result/skillopt-gpt5.2-xhigh/historical-high/healthy-native-artifacts'
h=load(root/'experiments/flink-pr142-remediation-20261225/review20270101/native/HISTORICAL_HIGH_REVIEW.json')
previous=[]
for r in h['accepted']:
    d=hist/r['rollout_id']
    llm=list(rows(d/'trajectory/llm_trajectory.jsonl'))
    acp=list(rows(d/'trajectory/acp_trajectory.jsonl'))
    assert len(llm)==r['provider_callbacks'] and all(x['request']['body']['reasoning_effort']=='high' for x in llm)
    err=[i for i,x in enumerate(llm) if x['response']['status_code']!=200]
    assert all(llm[i+1]['response']['status_code']==200 and llm[i+1]['request']['body']==llm[i]['request']['body'] for i in err)
    assert acp[-1]['iterations_used']==len(llm)-len(err)==r['parent_iterations']
    assert sha(d/'verifier/accuracy.json')==r['verifier_accuracy_sha256']
    previous.append(dict(id=r['rollout_id'],steps=len(llm)-len(err),recovered=len(err),reward=r['reward'],end=r['stop_reason']))
print('high',previous,flush=True)
old=root/'experiments/gpt52-generalization-xhigh-20261219'
pr=[]
for s in load(old/'plan.json')['tasks']['flink-query']['slots']:
    d=Path(s.get('output_path',old/'runs/flink-query'/s['split']/('run_%02d'%s['trial'])))
    m=load(d/'method_result.json')
    j=d/'jobs/skillopt'/m['rollout_id']
    llm=list(rows(j/'trajectory/llm_trajectory.jsonl'))
    assert m['agent_iterations']==len(llm) in (2,3) and not any(i['type']=='function_call' for i in llm[-1]['metadata']['provider_native_response']['output'])
    with tarfile.open(d/'actual-output.tar.gz') as arc:
        files={f.name.removeprefix('./'):hashlib.sha256(arc.extractfile(f).read()).hexdigest() for f in arc if f.isfile()}
    assert len(files)==4 and all(sha(Path(s['task_path'])/'environment/workspace'/n)==v for n,v in files.items())
    pr.append(dict(id=m['rollout_id'],steps=m['agent_iterations'],unchanged_files=len(files),reward=m['reward']))
print('old',collections.Counter(x['steps'] for x in pr))
ids=set()
accepted=[]
for s in plan['tasks']['flink-query']['slots']:
    d=Path(s['output_path'])
    if not (d/'INDEPENDENT_REVIEW.json').exists():continue
    review=load(d/'INDEPENDENT_REVIEW.json')
    m=load(d/'method_result.json')
    assert review['accepted'] and review['method_result_sha256']==sha(d/'method_result.json')
    j=d/'jobs/skillopt'/m['rollout_id']
    a=load(d/'INDEPENDENT_BEHAVIOR.json')
    assert a['behavior_accepted'] and all(sha(j/k)==v for k,v in a['original_local_evidence_sha256'].items())
    assert sha(d/'actual-output.tar.gz')==load(d/'OUTPUT_EXPORT.json')['sha256']
    assert sha(d/review['reviewed_gate'])==review['gate_sha256']
    t=load(d/review['reviewed_gate'])
    assert t['passed'] and t['httpx_send_entries']==len(t['requests'])==m['provider_requests']
    assert load(d/'resource_summary.json')['resource_gates_passed']
    if s['label'] in plan.get('verifier_recoveries',{}):
        from recover_check import validated
        receipt,v=validated(d)
        assert load(d/'INDEPENDENT_VERIFIER_REVIEW.json')['accepted'] and receipt['reward']==review['native_reward']
    else:
        assert load(j/'verifier/accuracy.json')['score']==float((j/'verifier/reward.txt').read_text())==m['reward']==review['native_reward']
    acp=list(rows(j/'trajectory/acp_trajectory.jsonl'))
    acts=[x['tool_call_id'] for x in acp if x['type']=='tool_call']
    tools=[];tokens=collections.Counter()
    for i,x in enumerate(rows(j/'trajectory/llm_trajectory.jsonl')):
        p=x['metadata']['provider_native_response']
        assert p['id'] not in ids and p['status']=='completed'
        ids.add(p['id'])
        assert x['response']['status_code']==200 and x['request']['body']['reasoning']['effort']=='xhigh'
        u=p['usage']
        assert u['total_tokens']==u['input_tokens']+u['output_tokens']
        tokens.update(input=u['input_tokens'],output=u['output_tokens'],cached=u['input_tokens_details']['cached_tokens'])
        tools.extend(k['call_id'] for k in p['output'] if k['type']=='function_call' and k['name']!='finish')
    assert i+1==m['provider_requests']
    assert collections.Counter(tools)==collections.Counter(acts)
    assert acp[-1]['iterations_used']==m['agent_iterations']<=60
    cost=(tokens['input']-tokens['cached'])*1.75+tokens['cached']*.175+tokens['output']*14
    assert abs(cost/1e6-m['cost_usd'])<1e-7
    rec=dict(id=m['rollout_id'],calls=i+1,matched_tools=len(acts),iterations=m['agent_iterations'],cost_usd=m['cost_usd'],tokens=tokens,original_reward=m['reward'],reward=review['native_reward'],gate=review['reviewed_gate'])
    print(rec,flush=True)
    accepted.append(rec)
data=dict(coverage='Historical high, original PR NativeV2 and independently accepted guarded replacements. Usage from original provider metadata. Cost checks reproduce logged estimates only, not billing.',prior_training=previous,original_pr=pr,accepted=accepted,excluded=plan['quarantine'],unique_responses=len(ids))
(b/'offline'/('CROSSCHECK_%02d.json'%len(accepted))).write_text(json.dumps(data,indent=2))
