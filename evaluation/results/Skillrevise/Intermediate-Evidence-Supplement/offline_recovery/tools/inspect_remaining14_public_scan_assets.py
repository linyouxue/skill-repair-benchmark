"""Inspect public task-specified DB and scanner metadata; never read grader answers."""
import gzip,json,time,urllib.request
from pathlib import Path
O=Path('/mnt/d/project/skillrevise-handoff-experiments/runs/remaining26-reexecution-20261216-r1')
def get(url):
 request=urllib.request.Request(url,headers={'User-Agent':'SkillRevise-evidence-reexecution/1.0','Accept':'application/json'})
 with urllib.request.urlopen(request,timeout=45) as response:
  raw=response.read(2*1024**2+1);assert len(raw)<=2*1024**2;return json.loads(raw)
out=dict(start=time.time(),scope='Public software-dependency-audit Dockerfile dataset plus scanner release metadata; no oracle used',state='checking')
try:
 repo=get('https://huggingface.co/api/datasets/zodi1121/skillbench-software-db');tree=get('https://huggingface.co/api/datasets/zodi1121/skillbench-software-db/tree/main?recursive=true')
 db=next(x for x in tree if x.get('path')=='db.zip');out['db']=dict(commit=repo['sha'],entry=db,url='https://huggingface.co/datasets/zodi1121/skillbench-software-db/resolve/'+repo['sha']+'/db.zip')
 # Use the original task's public apt repository, not rate-limited GitHub API.
 url='https://aquasecurity.github.io/trivy-repo/deb/dists/bookworm/main/binary-amd64/Packages.gz'
 with urllib.request.urlopen(url,timeout=45) as response:raw=response.read(2*1024**2+1)
 assert len(raw)<=2*1024**2;packages=gzip.decompress(raw).decode();candidates=[]
 for stanza in packages.split('\n\n'):
  fields=dict(line.split(': ',1) for line in stanza.splitlines() if ': ' in line and not line.startswith(' '))
  if fields.get('Package')=='trivy' and fields.get('Architecture')=='amd64':candidates.append(fields)
 assert candidates,'No task scanner apt entry';asset=max(candidates,key=lambda f:tuple(int(p) for p in f['Version'].split('-')[0].split('.') if p.isdigit()))
 out['trivy']=dict(version=asset['Version'],url='https://aquasecurity.github.io/trivy-repo/deb/'+asset['Filename'],bytes=int(asset['Size']),sha256=asset['SHA256'],format='deb',source='Original task apt repository, independently pinned current metadata, not historical version certification')
 out['state']='metadata_ready'
except Exception as e:out.update(state='blocked',error=type(e).__name__+': '+str(e))
out['end']=time.time();(O/'public_scanner_asset_inventory.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out),flush=True)
