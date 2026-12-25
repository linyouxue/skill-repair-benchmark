import json
from pathlib import Path

data=json.loads(Path('network.json').read_text())
print('keys',sorted(data.keys()))
for k in ['baseMVA','bus','gen','branch','gencost','reserve_capacity','reserve_requirement']:
    v=data.get(k)
    if v is None:
        continue
    if isinstance(v,list):
        n=len(v)
        row=v[0]
        if isinstance(row,list):
            rowlen=len(row)
        else:
            rowlen=None
        print(f"{k}: list len={n} row_is_list={isinstance(row,list)} rowlen={rowlen} first={row}")
    else:
        print(f"{k}: {type(v).__name__} {v}")
print('sample bus row',data['bus'][0])
print('sample gen row',data['gen'][0])
print('sample branch row',data['branch'][0])
print('sample gencost row',data['gencost'][0])
