"""Fetch pinned official generalization inputs and training diagnosis only.

Evaluation references are operator-only assets. Never forward them to repair.
No other method's frozen/repaired Skills or evaluation results are downloaded.
"""
from __future__ import annotations
import argparse, concurrent.futures, hashlib, json, urllib.request, time
from pathlib import Path

COMMIT = 'bd120cfadbfee5bdf4ce46e7cc9d0246d45c198c'
TASKS = ('flink-query','paper-anonymizer','reserves-at-risk-calc')
API = 'https://api.github.com/repos/linyouxue/skill-repair-benchmark'
FLINK_BASELINE = 'result/baseline/evidence/repair/flink-v2-repair-original-guard3-r02-checkpoint-01/'

def allowed(name):
    return (name in {'README.md','task.md'} or name.startswith(('environment/','verifier/','diagnosis/','tools/'))
            or name in {'evaluation/README.md','evaluation/prepare_task.py'}
            or (name.startswith('evaluation/') and '/results/' not in name
                and any('/'+part+'/' in '/'+name for part in ['inputs','verifier']))
            or name.startswith(FLINK_BASELINE))

def fetch(output, proxy):
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({'https':proxy,'http':proxy}) if proxy else urllib.request.ProxyHandler())
    def get(url):
        for attempt in range(3):
            try:
                req=urllib.request.Request(url,headers={'User-Agent':'SkillRevise-pinned-dataset-fetch'})
                with opener.open(req,timeout=60) as r:return r.read()
            except Exception:
                if attempt==2:raise
                time.sleep(2)
    records=[]
    for task in TASKS:
        listing=json.loads(get(API+'/contents/'+task+'?ref='+COMMIT))
        for entry in listing:
            if entry['type']=='file' and allowed(entry['name']):
                records.append(dict(path=task+'/'+entry['name'],sha=entry['sha'],size=entry['size']))
            elif entry['type']=='dir' and entry['name'] in {'environment','verifier','diagnosis','evaluation','tools','result','source'}:
                tree=json.loads(get(API+'/git/trees/'+entry['sha']+'?recursive=1'))
                if tree.get('truncated'):raise RuntimeError('Truncated dataset tree')
                for item in tree['tree']:
                    relative=entry['name']+'/'+item['path']
                    if item['type']=='blob' and item.get('mode')!='120000' and allowed(relative):
                        records.append(dict(path=task+'/'+relative,sha=item['sha'],size=item['size']))
    output.mkdir(parents=True,exist_ok=True)
    def one(record):
        path=output/record['path']
        def valid(raw):return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==record['sha']
        if path.exists():
            raw=path.read_bytes()
            if not valid(raw):raise RuntimeError('Existing file differs: '+str(path))
        else:
            raw=get('https://raw.githubusercontent.com/linyouxue/skill-repair-benchmark/'+COMMIT+'/'+record['path'])
            if not valid(raw):raise RuntimeError('Downloaded content checksum mismatch')
            path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
        return dict(record,sha256=hashlib.sha256(raw).hexdigest())
    print('Pinned commit:',COMMIT,'files:',len(records),'MiB:',round(sum(r['size'] for r in records)/2**20,2),flush=True)
    verified=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for n,record in enumerate(pool.map(one,records),1):
            verified.append(record)
            if n%25==0:print('Verified',n,'/',len(records),flush=True)
    (output/'DOWNLOAD_MANIFEST.json').write_text(json.dumps({'commit':COMMIT,'files':verified,
        'heldout_assets_role':'operator/executor only; not repair model inputs',
        'other_methods_repairs_downloaded':False},indent=2),encoding='utf-8')
    print('COMPLETE:',output,flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--proxy',default='')
    args=parser.parse_args();fetch(args.output,args.proxy)
