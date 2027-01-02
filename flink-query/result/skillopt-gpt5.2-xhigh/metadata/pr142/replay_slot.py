import sys
from pathlib import Path
src=Path(__file__).with_name('replay_guard.py')
m=Path(sys.argv[1]).resolve()
assert m.is_relative_to(src.resolve().parents[1]/'runs')
code=src.read_text().split('result=[]')[0].replace("REPORT=HERE/'GUARD_REPLAY.json'","REPORT=m/'TEXT_END_REPLAY.json'")
code=code.replace("cache=B/'uv_caches/repair_r02_a02/archive-v0'", "cache=HERE.parent/'runtime_uv_caches/flink-query/scale/run_01_attempt_04/archive-v0'")
exec(compile(code,str(src),'exec'))
llm=next(m.glob('jobs/skillopt/*/trajectory/llm_trajectory.jsonl'))
calls=[json.loads(line) for line in llm.open()]
outputs=[x['response']['body']['output'] for x in calls]
assert all(x['metadata']['provider_native_response']['status']=='completed' for x in calls)
acp=json.loads((m/'ACP_RETURN.json').read_bytes())
assert len(calls)==acp['iterations_used']<60 and acp['experimental_text_only_retry_exhausted']
content=[i+1 for i,out in enumerate(outputs) if classify_response(Message.from_llm_responses_output(out))==LLMResponseType.CONTENT]
assert len(content)==2 and content[-1]==len(calls)
expected=[x['name'] for out in outputs for x in out if x['type']=='function_call']
assert 'finish' not in expected
assert exercise(guard,outputs,len(outputs),1,True)==expected
assert exercise(disabled,outputs,content[0],0,False)==[x['name'] for out in outputs[:content[0]] for x in out if x['type']=='function_call']
report=dict(rollout_id=llm.parents[1].name,llm_sha256=sha(llm),guard_sha256=sha(new),offline=True,
    network_calls=0,commands_executed=0,tool_dispatch_count=len(expected),text_only_ordinals=content,
    baseline_stop=content[0],guard_stop=content[-1],guard_exhausted=True,passed=True)
print(report)
with REPORT.open('x') as out:json.dump(report,out,indent=2)
