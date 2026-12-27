"""Restore the selected 27 historical Control baselines without executing task code."""
from pathlib import Path,PurePosixPath
import argparse,json,hashlib,zipfile,urllib.request,urllib.parse,io,os
BRANCH='results/skillgrad-control27-fullgold-a007-evidence-20261223'
SCOPE='evaluation/results/SkillGrad/control27_fullgold_a007_evidence_20261223'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def fetch(url):
 with urllib.request.urlopen(urllib.request.Request(urllib.parse.quote(url,safe=':/%'),headers={'User-Agent':'SkillGrad-evidence-restore'}),timeout=180) as response:return response.read()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('destination',type=Path);p.add_argument('--control-id');p.add_argument('--verify-only',action='store_true');p.add_argument('--fetch-missing',action='store_true');a=p.parse_args()
 root=Path(__file__).resolve().parent.parent
 files=json.loads((root/'controls/file_manifest.json').read_text());archives=json.loads((root/'controls/archive_index.json').read_text())
 chosen=[x for x in files if not a.control_id or x['control_id']==a.control_id];assert chosen,'No matching control_id'
 target=a.destination.resolve()
 if os.name=='nt' and not str(target).startswith('\\\\?\\'):target=Path('\\\\?\\'+str(target))
 if not a.verify_only:
  if target.exists() and any(target.iterdir()):raise FileExistsError('Destination must be absent or empty')
  target.mkdir(parents=True,exist_ok=True)
 count=0
 def consume(entry,raw):
  nonlocal count
  assert len(raw)==entry['published_bytes'] and sha(raw)==entry['published_sha256'],entry['path']
  path=entry['path'];parts=PurePosixPath(path).parts
  if '..' in parts or path.startswith(('/','\\')) or '\\' in path:raise ValueError('Unsafe path')
  dest=(target/path).resolve()
  if not dest.is_relative_to(target):raise ValueError('Path escape')
  if not a.verify_only:dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
  count+=1
 base='https://raw.githubusercontent.com/linyouxue/skill-repair-benchmark/'+BRANCH+'/'+SCOPE+'/'
 for group in sorted({x['archive_group'] for x in chosen if x['storage']=='NEW_ARCHIVE_OBJECT'}):
  archive=archives[group];parts=[]
  for part in archive['files']:
   path=root/part['file']
   if path.exists():raw=path.read_bytes()
   elif a.fetch_missing:raw=fetch(base+part['file'])
   else:raise FileNotFoundError(part['file']+' missing; download or use --fetch-missing')
   assert len(raw)==part['bytes'] and sha(raw)==part['sha256'];parts.append(raw)
  raw=b''.join(parts);assert len(raw)==archive['zip_bytes'] and sha(raw)==archive['zip_sha256']
  with zipfile.ZipFile(io.BytesIO(raw)) as z:
   for entry in chosen:
    if entry.get('archive_group')==group:consume(entry,z.read(entry['object']))
 for entry in chosen:
  if entry['storage']=='EXISTING_GITHUB_BLOB':consume(entry,fetch(entry['url']))
 assert count==len(chosen)
 print(json.dumps({'status':'VERIFIED' if a.verify_only else 'RESTORED','control_id':a.control_id,'files':count,'archived_code_executed':False}))
if __name__=='__main__':main()
