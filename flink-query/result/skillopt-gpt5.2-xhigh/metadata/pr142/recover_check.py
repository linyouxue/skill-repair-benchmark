"""Verify original unmodified evidence plus isolated native regrade. No changes to jobs."""
import hashlib,json,subprocess,sys,shutil,tempfile
from pathlib import Path
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def load(f):return json.loads(f.read_bytes())
def validated(d):
    m=load(d/'method_result.json')
    j=d/'jobs'/'skillopt'/m['rollout_id']
    receipt=d/'VERIFIER_RECOVERY.json'
    r=load(receipt)
    assert r['passed'] and r['original_method_result_sha256']==sha(d/'method_result.json')
    assert r['model_calls']==0 and r['return_code']==0 and r['oom_killed']=='false'
    assert r['output_sha256']==sha(d/'actual-output.tar.gz')==load(d/'OUTPUT_EXPORT.json')['sha256']
    assert load(d/'ENVIRONMENT_ACCEPTANCE.json')['failure_classes']==['native_execution_incomplete']
    assert m['reward'] is None and m['verifier_error']==r['prior_error'] and m['error'] is None
    assert all(m[k] for k in ('protocol_evidence_valid','trajectory_complete','iteration_accounting_complete','skill_exposure_verified'))
    v=d/r['directory']/'verifier'
    for k,h in r['files'].items():assert sha(v/k)==h,k
    acc=load(v/'accuracy.json')
    assert acc['reward']==acc['score']==float((v/'reward.txt').read_text())==r['reward']
    assert acc['correct_items']==r['correct_items'] and acc['total_items']==r['total_items']
    assert r['task_passed']==acc['task_passed']
    assert not list((j/'verifier').iterdir())
    return r,v
if __name__=='__main__':
    d=Path(sys.argv[1]).resolve()
    r,v=validated(d)
    j=d/'jobs'/'skillopt'/r['rollout_id']
    validator=Path(__file__).resolve().parents[2]/'skill-repair-benchmark/.agents/skills/benchflow-experiment-review/scripts/validate_run_artifacts.py'
    def check(folder):
        run=subprocess.run([sys.executable,str(validator),str(folder),'--json'],capture_output=True,check=False)
        return json.loads(run.stdout)
    orig=check(j)
    assert not orig['healthy'] and orig['rollouts'][0]['issues']==['missing verifier reward/score']
    with tempfile.TemporaryDirectory() as tmp:
        job=Path(tmp)/j.name
        shutil.copytree(j,job)
        shutil.copytree(v,job/'verifier',dirs_exist_ok=True)
        data=load(job/'result.json')
        assert data['rewards'] is None
        data['rewards']={'reward':r['reward']}
        (job/'result.json').write_text(json.dumps(data))
        verified=check(job)
        assert verified['healthy'],verified['rollouts'][0]['issues']
    report=dict(original_healthy=False,original_issues=orig['rollouts'][0]['issues'],derived_copy_healthy=True,validator_sha256=sha(validator),
     scope='Temporary derived copy only: copy recovered verifier files and populate result.rewards.reward from separate receipt. Original verifier error retained. No edits to native job or training export. Raw validator remains unhealthy.',
     original_result_sha256=sha(j/'result.json'),receipt_sha256=sha(d/'VERIFIER_RECOVERY.json'),recovered_reward=r['reward'])
    with (d/'RECOVERY_VALIDATION.json').open('x') as out:json.dump(report,out,indent=2)
    print(report)
