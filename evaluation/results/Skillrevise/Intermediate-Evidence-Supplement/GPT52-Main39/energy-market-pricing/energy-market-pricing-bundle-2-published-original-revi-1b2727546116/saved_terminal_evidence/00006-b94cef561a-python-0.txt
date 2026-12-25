import json
from pathlib import Path
p=Path('network.json')
data=json.loads(p.read_text())
print('keys',sorted(data.keys()))
for k in ['baseMVA','bus','gen','branch','gencost','reserve_capacity','reserve_requirement']:
    if k in data:
        v=data[k]
        if isinstance(v,list):
            print(k,'list len',len(v),'rowlen',len(v[0]) if v else None)
        else:
            print(k,type(v),v)
print('sample bus row',data['bus'][0])
print('sample gen row',data['gen'][0])
print('sample branch row',data['branch'][0])
print('sample gencost row',data['gencost'][0])
