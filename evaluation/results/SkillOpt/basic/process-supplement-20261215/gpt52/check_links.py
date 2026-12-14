#!/usr/bin/env python3
"""Read-only Git-tree check of generated source references; no remote fetch."""
from pathlib import Path
import json, subprocess, os
ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).resolve().parent
PKG='evaluation/results/SkillOpt-GPT52-31-EvidenceFix-20261018'
BASELINE='evaluation/results/GPT52-AllTasks-RepresentativeRuns-20260916'
env=dict(os.environ,GIT_NO_LAZY_FETCH='1')
def ls(repo,ref,path=None):
    cmd=['git','-C',str(ROOT/repo),'ls-tree','-r','--name-only',ref]
    if path: cmd+=['--',path]
    return set(subprocess.check_output(cmd,env=env).decode().splitlines())
files={PKG+'/'+s for s in ls('main-upload-worktree','7b79c14be7e8d4ac8958e7fa2d9e6916e96ba9f8')}
files |= ls('eval/skill-repair-benchmark','fdedc4277a67d460db5ef4cf4a82e47b91f3058a',BASELINE)
def walk(v):
    if isinstance(v,dict):
        if 'repository_path' in v and 'source_commit' in v: yield v
        for x in v.values(): yield from walk(x)
    elif isinstance(v,list):
        for x in v: yield from walk(x)
missing=[]; manual=[]; seen=set()
for f in OUT.rglob('*.json'):
    if f.name == 'repository_link_validation.json': continue
    for r in walk(json.loads(f.read_text())):
        key=(r['source_commit'],r['repository_path'])
        if key in seen: continue
        seen.add(key); path=key[1]
        if 'SkillOpt-adapted-gpt52' in path:
            manual.append(r);continue
        if path not in files and not any(x.startswith(path+'/') for x in files):
            missing.append({'json':str(f.relative_to(OUT)),**r})
record={'unique_repository_references':len(seen),'formal_archive_tree_verified':'7b79c14be7e8d4ac8958e7fa2d9e6916e96ba9f8',
        'baseline_ref_verified':'fdedc4277a67d460db5ef4cf4a82e47b91f3058a','missing':missing,'remote_parent_review_required':manual,
        'note':'Formal archive paths validated against identical archive tree, not an available local object for current main commit. Legacy PACKAGING model fields provided by parent remote review.'}
(OUT/'repository_link_validation.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'unique_refs':len(seen),'missing':len(missing),'parent_reviewed_legacy':len(manual)}))
assert not missing
