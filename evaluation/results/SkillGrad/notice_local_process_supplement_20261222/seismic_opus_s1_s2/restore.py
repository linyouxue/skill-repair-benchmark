from pathlib import Path,PurePosixPath
import json,hashlib,io,zipfile,sys
r=Path(__file__).resolve().parent;dest=Path(sys.argv[1]).resolve()
if dest.exists() and any(dest.iterdir()):raise ValueError('Use a new empty destination')
a=json.loads((r/'archive_index.json').read_text());data=[]
for part in a['parts']:
 b=(r/part['file']).read_bytes();assert len(b)==part['bytes'] and hashlib.sha256(b).hexdigest()==part['sha256'];data.append(b)
b=b''.join(data);assert hashlib.sha256(b).hexdigest()==a['zip_sha256'];count=0
with zipfile.ZipFile(io.BytesIO(b)) as z:
 for e in json.loads((r/'file_manifest.json').read_text()):
  n=e['path'];assert not n.startswith('/') and '..' not in PurePosixPath(n).parts and ':' not in n and '\\' not in n
  raw=z.read(n);assert len(raw)==e['bytes'] and hashlib.sha256(raw).hexdigest()==e['sha256'];p=dest/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);count+=1
print(json.dumps({'restored_files':count}))
