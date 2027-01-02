"""Recheck immutable archived PR142 native evidence after relocation of the validator."""
import hashlib,sys,json,types
from pathlib import Path
import native_responses_call_bundle as bundle
b=Path(__file__).resolve().parents[1]
root=b.parents[1]
d=b/'runs/flink-query/scale/run_01_attempt_06'
def load(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
original=b/'before-a06-check/native_responses_call_bundle.py'
assert original.read_bytes().replace(b'resolve().parents[6]',b'resolve().parents[3]')==Path(bundle.__file__).read_bytes()
p=load(d/'EXECUTION_PLAN.json')
comp=p['native_responses_transport']['components']
assert comp['bundle']['sha256']==sha(original)
assert load(d/'ENVIRONMENT_ACCEPTANCE.json')['failure_classes']==['native_Responses_terminal_evidence_invalid']
assert load(d/'NATIVE_RESPONSES_TRANSPORT_GATE.json')['error_class']=='FileNotFoundError'
for k in comp:
 if k!='bundle':assert sha(root/comp[k]['file'])==comp[k]['sha256']
source=root/comp['gate']['file']
gate=types.ModuleType('archived_gate')
code=source.read_text()
# Retained PID, native stop and final captures replace the live process poll.
start=code.index('    process = row.get(',code.index('def request_gate('))
stop=code.index('    root = Path(',start)
assert code[start:stop].count('\n')==2
code=code[:start]+"    pid = row['process_pid']\n"+code[stop:].replace("process.pid","pid")
exec(compile(code,str(source),'exec'),gate.__dict__)
public=d/'gateway-native-responses'
runtime=load(public/'NATIVE_RESPONSES_RUNTIME.json')
row,=runtime['runtimes']
assert not runtime['errors'] and row['child_health_verified'] and row['writer_returned']
assert row['process_pid']==load(d/'method_result.json')['provider_route_evidence']['actual_proxy_pid']
assert any(x['phase']=='immediately_before_native_rmtree' and x['proxy_process_exited'] for x in row['captures'])
assert row['captures'][-1]['phase']=='after_native_stop' and row['captures'][-1]['proxy_process_exited']
log=load(d/'gateway-logs/GATEWAY_LOG_RETENTION.json')
assert not log['errors'] and log['artifact_retention_gate'] and log['all_registered_runtimes_have_final_logs'] and log['all_registered_credential_refs_resolved']
row['private_capture_root']=str(root/'.local/native-responses-formal-vault'/b.name/d.relative_to(b)/row['id'])
owner=types.SimpleNamespace(records={row['id']:row},errors=runtime['errors'],public_root=public)
ex=[json.loads(line) for line in next(d.glob('jobs/skillopt/*/trajectory/llm_trajectory.jsonl')).open()]
assert len(ex)==60
sources={k:dict(file=str(root/comp[k]['file']),sha256=comp[k]['sha256']) for k in ('post','parent','plane','capture')}
report=gate.request_gate(owner,ex,bundle,component_sources=sources)
assert report['passed'] and len(report['requests'])==60
report.update(scope='Posthoc only. Original failed gate retained. Validator root fixed, archived child PID and snapshots verify shutdown in lieu of live polling.',original_bundle_sha256=sha(original),
 posthoc_bundle_sha256=sha(Path(bundle.__file__)),recheck_sha256=sha(Path(__file__)),original_gate_sha256=sha(d/'NATIVE_RESPONSES_TRANSPORT_GATE.json'),native_log_retention=True,
 native_shutdown_by_retained_snapshots=True,original_method_result_sha256=sha(d/'method_result.json'))
print('verified',len(report['requests']))
data=json.dumps(report,indent=2)
out=d/'POSTHOC_TRANSPORT_GATE.json'
if out.exists():assert out.read_text()==data
else:out.write_text(data)
