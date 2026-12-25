import re, pathlib
p=pathlib.Path('/app/workspace/out.txt')
assert p.exists() and p.stat().st_size>0, 'output missing/empty'
pat=re.compile(r'^\((\d+),(\d+)\)$')
with p.open() as f:
    for i,line in enumerate(f,1):
        line=line.strip()
        m=pat.match(line)
        if not m:
            raise SystemExit(f'bad line {i}: {line!r}')
print('lines',sum(1 for _ in p.open()))
print('sample', [next(iter(p.open())).strip()])
