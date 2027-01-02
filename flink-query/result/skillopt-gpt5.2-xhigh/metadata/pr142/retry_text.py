"""Prepare one independently identified early stop. No credentials, execution or score threshold."""
import json,shutil,hashlib,sys,fcntl
from pathlib import Path
if not __debug__:raise RuntimeError('checks required')
b=Path(__file__).resolve().parent
lock=(b/'.lock').open('a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
p=load(b/'plan.json')
approval=load(b/'AGENT_PREFLIGHT.json')
assert approval['approved'] and approval['plan_sha256']==sha(b/'plan.json')
n=int(sys.argv[1])
assert 1<=n<=9
slots=p['tasks']['flink-query']['slots']
s=slots[n-1]
src=Path(s['output_path'])
for previous in slots[:n-1]:assert load(Path(previous['output_path'])/'INDEPENDENT_REVIEW.json')['accepted']
assert not (src/'INDEPENDENT_REVIEW.json').exists()
audit=load(src/'INDEPENDENT_BEHAVIOR.json')
m=load(src/'method_result.json')
meta=load(src/'ACP_RETURN.json')
r=load(src/'TEXT_END_REPLAY.json')
assert r['passed'] and r['guard_stop']==m['agent_iterations']<60 and meta['experimental_text_only_retry_exhausted']
assert audit['behavior_accepted'] is False and audit['rerun_required'] is True
assert audit['rollout_id']==m['rollout_id']==r['rollout_id']
assert audit['method_result_sha256']==sha(src/'method_result.json')
previous=s['attempt']
next_a=previous+1
label=s['label'].removesuffix(f'-a{previous:02}')+f'-a{next_a:02}'
archive=b/('before-'+label)
archive.mkdir()
for name in ['plan.json','AGENT_PREFLIGHT.json','run.py']:shutil.copy2(b/name,archive/name)
p['quarantine'].append(dict(split=s['split'],trial=s['trial'],attempt=previous,rollout_id=m['rollout_id'],
 reason='unexecuted next step only, no final conclusion, budget left after one continuation',accepted=False,action='same settings fresh retry',next_attempt_label=label,
 iterations=m['agent_iterations'],termination_reason=m['termination_reason'],reward=m['reward'],cost_usd=m['cost_usd'],
 method_result_sha256=sha(src/'method_result.json'),review_sha256=sha(src/'INDEPENDENT_BEHAVIOR.json'),replay_sha256=sha(src/'TEXT_END_REPLAY.json')))
old=Path(s['task_path'])
for k in ('cache','output_path','task_path'):s[k]=s[k].replace(f'attempt_{previous:02}',f'attempt_{next_a:02}')
assert not Path(s['output_path']).exists()
Path(s['cache']).mkdir()
dst=Path(s['task_path'])
shutil.copytree(old,dst)
rel='environment/docker-compose.yaml'
f=dst/rel
f.write_text(f.read_text().replace(f'attempt_{previous:02}',f'attempt_{next_a:02}').replace(s['label'],label))
s['prepared_sha256'][rel]=sha(f)
s.update(attempt=next_a,label=label)
(b/'plan.json').write_text(json.dumps(p,indent=2))
(b/'AGENT_PREFLIGHT.json').rename(archive/'original.json')
print(label,sha(b/'plan.json'))
