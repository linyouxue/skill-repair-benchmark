"""Restore preserved VM originals into a new directory; never executes archived task code."""
from pathlib import Path, PurePosixPath
import argparse, hashlib, json, zipfile, io, os, urllib.request

def sha(data):return hashlib.sha256(data).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('destination',type=Path);p.add_argument('--task',choices=['fix-druid-loophole-cve','syzkaller-ppdev-syzlang']);p.add_argument('--verify-only',action='store_true');p.add_argument('--fetch-missing',action='store_true');args=p.parse_args()
 root=Path(__file__).resolve().parent;manifest=json.loads((root/'file_manifest.json').read_text(encoding='utf8'));archives=json.loads((root/'archive_index.json').read_text(encoding='utf8'));entries=[e for e in manifest if not args.task or e['task_id']==args.task]
 target=args.destination.resolve()
 if os.name=='nt' and not str(target).startswith('\\\\?\\'):target=Path('\\\\?\\'+str(target))
 if not args.verify_only:
  if target.exists() and any(target.iterdir()):raise FileExistsError('Destination must be absent or empty')
  target.mkdir(parents=True,exist_ok=True)
 base='https://raw.githubusercontent.com/linyouxue/skill-repair-benchmark/results/skillgrad-gpt52-main31-process-evidence-20261222/evaluation/results/SkillGrad/main31_process_evidence_20261222/recovered_two_task_chains/'
 count=0
 for group in sorted({e['archive_group'] for e in entries}):
  a=archives[group];parts=[]
  for part in a['files']:
   local=root/part['file']
   if local.exists():data=local.read_bytes()
   elif args.fetch_missing:data=urllib.request.urlopen(base+part['file'],timeout=180).read()
   else:raise FileNotFoundError(part['file'])
   assert len(data)==part['bytes'] and sha(data)==part['sha256'],part['file'];parts.append(data)
  raw=b''.join(parts);assert len(raw)==a['zip_bytes'] and sha(raw)==a['zip_sha256']
  with zipfile.ZipFile(io.BytesIO(raw)) as z:
   for e in entries:
    if e['archive_group']!=group:continue
    path=e['path'];pieces=PurePosixPath(path).parts
    if not pieces or '..' in pieces or path.startswith('/') or '\\' in path or ':' in path:raise ValueError('Unsafe source path')
    data=z.read(e['object']);assert len(data)==e['bytes'] and sha(data)==e['sha256'],path
    if not args.verify_only:
     out=target.joinpath(*pieces);out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(data)
    count+=1
 assert count==len(entries)
 print(json.dumps({'status':'VERIFIED' if args.verify_only else 'RESTORED','files':count,'task':args.task,'original_paths_preserved_below_destination':True}))
if __name__=='__main__':main()
