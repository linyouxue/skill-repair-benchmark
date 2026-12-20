"""Reassemble, verify and safely extract all evidence ZIPs using Python 3."""
from pathlib import Path
import hashlib,io,json,zipfile,argparse

root=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('destination',type=Path)
args=parser.parse_args()
dest=args.destination.resolve()
dest.mkdir(parents=True,exist_ok=True)
manifest=json.loads((root/'file_manifest.json').read_text(encoding='utf8'))
expected={x['source_path']:x['published_sha256'] for x in manifest}
seen=set()
for group,record in json.loads((root/'archive_index.json').read_text(encoding='utf8')).items():
    data=b''.join((root/name).read_bytes() for name in record['files'])
    assert hashlib.sha256(data).hexdigest()==record['zip_sha256'],group
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for name in archive.namelist():
            target=(dest/name).resolve()
            if not target.is_relative_to(dest):raise ValueError('Unsafe ZIP path: '+name)
            data=archive.read(name)
            assert hashlib.sha256(data).hexdigest()==expected[name],name
            if target.exists() and target.read_bytes()!=data:raise FileExistsError(str(target))
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(data)
            seen.add(name)
assert seen==set(expected)
print('Verified and extracted',len(seen),'files to',dest)
