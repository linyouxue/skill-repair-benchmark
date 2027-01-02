"""Restore historical publication files; never execute archived task code."""
from pathlib import Path,PurePosixPath
import argparse,json,hashlib,zipfile,io,urllib.request,urllib.parse,os
BRANCH='results/skillgrad-notice-local-process-supplement-20261222'
SCOPE='evaluation/results/SkillGrad/notice_local_process_supplement_20261222'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def readurl(url):
 with urllib.request.urlopen(urllib.request.Request(urllib.parse.quote(url,safe=':/%'),headers={'User-Agent':'SkillGrad-evidence-restore'}),timeout=180) as r:return r.read()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('destination',type=Path);p.add_argument('--lane',choices=['controlled22','opus15','jpg']);p.add_argument('--condition',help='Control condition directory (location-data-to-d3 uses pilot-location-data-to-d3), Opus task id, or JPG rollout id');p.add_argument('--verify-only',action='store_true');p.add_argument('--fetch-missing',action='store_true');args=p.parse_args()
 root=Path(__file__).resolve().parent;files=json.loads((root/'file_manifest.json').read_text());archives=json.loads((root/'archive_index.json').read_text());target=args.destination.resolve()
 if os.name=='nt' and not str(target).startswith('\\\\?\\'):target=Path('\\\\?\\'+str(target))
 selected=[x for x in files if (not args.lane or x['path'].split('/')[0]==args.lane) and (not args.condition or args.condition in PurePosixPath(x['path']).parts)]
 if not selected:raise ValueError('No matching files')
 if not args.verify_only:
  if target.exists() and any(target.iterdir()):raise FileExistsError('Destination must be absent or empty')
  target.mkdir(parents=True,exist_ok=True)
 base='https://raw.githubusercontent.com/linyouxue/skill-repair-benchmark/'+BRANCH+'/'+SCOPE+'/'
 checked=0
 def consume(entry,data):
  nonlocal checked
  assert len(data)==entry['published_bytes'] and sha(data)==entry['published_sha256'],entry['path']
  path=entry['path'];parts=PurePosixPath(path).parts
  if '..' in parts or path.startswith(('/','\\')) or '\\' in path:raise ValueError('Unsafe path')
  dest=(target/path).resolve()
  if not dest.is_relative_to(target):raise ValueError('Path escape')
  if not args.verify_only:dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
  checked+=1
 for group in sorted({x['archive_group'] for x in selected if x['storage']=='NEW_ARCHIVE_OBJECT'}):
  a=archives[group];chunks=[]
  for part in a['files']:
   local=root/part['file']
   if local.exists():raw=local.read_bytes()
   elif args.fetch_missing:raw=readurl(base+part['file'])
   else:raise FileNotFoundError(part['file']+' missing; download the archive part or use --fetch-missing')
   assert len(raw)==part['bytes'] and sha(raw)==part['sha256'];chunks.append(raw)
  raw=b''.join(chunks);assert len(raw)==a['zip_bytes'] and sha(raw)==a['zip_sha256']
  with zipfile.ZipFile(io.BytesIO(raw)) as z:
   for entry in selected:
    if entry.get('archive_group')==group:consume(entry,z.read(entry['object']))
 for entry in selected:
  if entry['storage']=='EXISTING_GITHUB_BLOB':consume(entry,readurl(entry['url']))
 assert checked==len(selected)
 print(json.dumps({'status':'VERIFIED' if args.verify_only else 'RESTORED','files':checked,'lane':args.lane,'condition':args.condition,'archived_code_executed':False}))
if __name__=='__main__':main()
