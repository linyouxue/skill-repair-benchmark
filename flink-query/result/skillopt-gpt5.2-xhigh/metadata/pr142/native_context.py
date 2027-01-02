from pathlib import Path
import sys, json, hashlib
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/full-context-v7-preparation'))
import derive_full_context_training_v7 as v
def sha(data):return hashlib.sha256(data).hexdigest()
def contexts(src):
    gate_file=src/('POSTHOC_TRANSPORT_GATE.json' if (src/'POSTHOC_TRANSPORT_GATE.json').is_file() else 'NATIVE_RESPONSES_TRANSPORT_GATE.json')
    gate=json.loads(gate_file.read_bytes())
    m=json.loads((src/'method_result.json').read_bytes())
    llm=src/'jobs/skillopt'/m['rollout_id']/'trajectory/llm_trajectory.jsonl'
    exchanges=[json.loads(line) for line in llm.open() if line.strip()]
    assert gate['passed'] and gate['callbacks']==len(exchanges)==len(gate['requests'])
    providers=[x['metadata']['provider_native_response'] for x in exchanges]
    links=[]
    for i,(x,p) in enumerate(zip(exchanges,providers)):
        r,=[r for r in gate['requests'] if x['metadata']['provider_capture_id']==r['transport_id']]
        assert r['passed'] and r['terminal_status']==p['status']=='completed'
        assert p['model']==r['provider_model']
        links.append(dict(exchange_index=i,capture_id=r['capture_id'],transport_id=r['transport_id'],
            provider_response_id=p['id'],frontend_response_id=x['response']['body']['id'],
            request_body_sha256=v.digest(x['request']['body']),native_response_sha256=v.digest(x['response']['body']),
            provider_terminal_sha256=v.digest(p),exchange_canonical_sha256=v.digest(x),
            source_sha256=r['source_sha256'],artifact_sha256=r['artifact_sha256']))
    derived=v.derive_native_views(exchanges,providers,links,native_trial_metadata={k:m[k] for k in ('rollout_id','model','stage','reasoning_effort','reward','cost_usd','agent_iterations','termination_reason')})
    views=derived.pop('views')
    data=b''.join(v.encoded(row)+b'\n' for row in views)
    for x,line in zip(exchanges,data.splitlines(),strict=True):
        row=json.loads(line)
        assert row['request_body']==x['request']['body']
        assert row['native_response_body']==x['response']['body']
        assert row['native_exchange_metadata']==x['metadata']
        assert row['provider_terminal_response']==x['metadata']['provider_native_response']
    derived.update(v7_projection_code_sha256=sha(Path(v.__file__).read_bytes()),builder_sha256=sha(Path(__file__).read_bytes()),
        original_llm_sha256=sha(llm.read_bytes()),views_sha256_before_public_redaction=sha(data),
        current_gate_sha256=sha(gate_file.read_bytes()),
        note='Per-call logged JSON projection using V7 core with new execution gates. Original trial preserved. No flattening or training-readiness claim.')
    return derived,data
if __name__=='__main__':
    manifest,data=contexts(Path(sys.argv[1]))
    print(len(data),manifest['source_exchange_count'])
