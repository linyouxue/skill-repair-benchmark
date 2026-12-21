"""Verify and restore GPT MAIN31 historical evidence; never executes archived task code."""
from pathlib import Path,PurePosixPath
import argparse,json,hashlib,zipfile,io,urllib.request,os
def sha(x):return hashlib.sha256(x).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('destination',type=Path);p.add_argument('--task',help='Optional task id; default restores local29 only');p.add_argument('--include-older-syzkaller',action='store_true');p.add_argument('--fetch-missing',action='store_true',help='Download missing pinned-hash archive parts from this publication branch');p.add_argument('--verify-only',action='store_true');args=p.parse_args()
 root=Path(__file__).resolve().parent;manifest=json.loads((root/'file_manifest.json').read_text(encoding='utf8'));archives=json.loads((root/'archive_index.json').read_text(encoding='utf8'))
 files=[x for x in manifest if (x['path'].startswith('local29/') and (not args.task or x['path'].split('/')[1]==args.task)) or (args.include_older_syzkaller and x['path'].startswith('syzkaller_export/'))]
 if not files:raise ValueError('No matching task')
 target=args.destination.resolve()
 if os.name=='nt' and not str(target).startswith('\\\\?\\'):
  target=Path('\\\\?\\'+str(target))
 if not args.verify_only:
  if target.exists() and any(target.iterdir()):raise FileExistsError('Destination must be absent or empty')
  target.mkdir(parents=True,exist_ok=True)
 expected={x['path']:x for x in files};groups={x['archive_group'] for x in files};seen=set();count=0
 base='https://raw.githubusercontent.com/linyouxue/skill-repair-benchmark/results/skillgrad-gpt52-main31-process-evidence-20261222/evaluation/results/SkillGrad/main31_process_evidence_20261222/'
 for group in sorted(groups):
  a=archives[group];data=[]
  for part in a['files']:
   local=root/part['file']
   if not local.exists():
    if not args.fetch_missing:raise FileNotFoundError('Missing '+part['file']+'; download it or use --fetch-missing')
    raw=urllib.request.urlopen(base+part['file'],timeout=180).read();assert len(raw)==part['bytes'] and sha(raw)==part['sha256']
   else:raw=local.read_bytes()
   assert len(raw)==part['bytes'] and sha(raw)==part['sha256'],part['file'];data.append(raw)
  rawzip=b''.join(data);assert len(rawzip)==a['zip_bytes'] and sha(rawzip)==a['zip_sha256']
  with zipfile.ZipFile(io.BytesIO(rawzip)) as z:
   for path,entry in expected.items():
    if entry['archive_group']!=group:continue
    raw=z.read(entry['object']);assert len(raw)==entry['published_bytes'] and sha(raw)==entry['published_sha256'],path
    pieces=PurePosixPath(path).parts
    if '..' in pieces or path.startswith(('/','\\')) or '\\' in path:raise ValueError('Unsafe path')
    dest=(target/path).resolve()
    if not dest.is_relative_to(target):raise ValueError('Path escape')
    if not args.verify_only:dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
    seen.add(path);count+=1
 assert seen==set(expected)
 print(json.dumps({'status':'VERIFIED' if args.verify_only else 'RESTORED','files':count,'task':args.task,'source_or_published':'published bytes; source hashes and any publication redactions listed separately'}))
if __name__=='__main__':main()
