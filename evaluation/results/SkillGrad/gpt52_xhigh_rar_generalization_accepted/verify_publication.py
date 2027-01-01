"""Offline archive verification. No provider or verifier execution."""
from pathlib import Path
import csv,gzip,hashlib,json

ROOT=Path(__file__).resolve().parent
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def load(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def skill_hash(root,native=False):
    digest=hashlib.sha256()
    for path in sorted((p for p in root.rglob('*') if p.is_file()),key=lambda p:p.relative_to(root).as_posix()):
        name=path.relative_to(root).as_posix().encode();body=path.read_bytes()
        if native:
            digest.update(len(name).to_bytes(8,'big'));digest.update(name)
            digest.update(len(body).to_bytes(8,'big'));digest.update(body)
        else:
            digest.update(name);digest.update(b'\0');digest.update(body);digest.update(b'\0')
    return digest.hexdigest()

def verify(check_manifest=True):
    count=0
    if check_manifest:
        for line in (ROOT/'SHA256SUMS').read_text(encoding='utf-8').splitlines():
            expected,relative=line.split('  ',1);path=(ROOT/relative).resolve()
            assert path.is_relative_to(ROOT.resolve()),relative
            assert sha(path)==expected,relative
            count+=1
    data=load(ROOT/'results/TRAINING_AND_GENERALIZATION.json')
    scores=[]
    for row in data['training']+data['generalization']:
        run=ROOT/row['run_path'];acc=load(run/'verifier/accuracy.json')
        ctrf=load(run/'verifier/ctrf.json')['results'];reward=float((run/'verifier/reward.txt').read_text())
        assert acc['total_items']==len(acc['item_feedback'])==len(ctrf['tests'])==43
        correct=sum(bool(x['correct']) for x in acc['item_feedback'])
        assert correct==acc['correct_items']==ctrf['summary']['passed']==row['correct_items']
        assert abs(correct/43-reward)<1e-12 and abs(row['reward']-reward)<1e-12
        assert {x['section']+':'+x['item']:bool(x['correct']) for x in acc['item_feedback']}=={x['name']:x['status']=='passed' for x in ctrf['tests']}
        assert sha(run/'artifacts/rar_result.xlsx')==row['excel_sha256']
        assert sha(run/'verifier/ctrf.json')==row['ctrf_sha256']
        bundle=ROOT/'training/skills'/row['skill']
        assert skill_hash(bundle)==row['skillgrad_tree_sha256']
        assert 'sha256:'+skill_hash(bundle,True)==row['native_executor_skill_bundle_sha256']
        scores.append(correct)
    assert scores==[23,17,27,16,43,27,43,43]
    final=ROOT/'tasks/reserves-at-risk-calc/repaired_skill'
    assert skill_hash(final)==skill_hash(ROOT/'training/skills/S5')==data['final_skill_tree_sha256']
    assert data['acceptance']=='PASS_WITH_DOCUMENTED_LIMITATION'
    gz_count=0
    for p in ROOT.rglob('*.gz'):
        raw=gzip.decompress(p.read_bytes())
        for line in raw.decode('utf-8').splitlines():
            if line.strip():json.loads(line)
        gz_count+=1
    for row in load(ROOT/'PROVENANCE.json')['records']:
        p=ROOT/row['public_path']
        assert sha(p)==row['public_sha256']
        if row['policy']=='byte_exact':assert sha(p)==row['source_sha256']
    return {'status':'PASS','files_checked':count,'scores':scores,'final_skill_tree_sha256':skill_hash(final),'gzip_jsonl_checked':gz_count,'model_requests':0,'verifier_runs':0}

if __name__=='__main__':print(json.dumps(verify(),indent=2))
