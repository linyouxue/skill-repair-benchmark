import json
from pathlib import Path

data=json.loads(Path('network.json').read_text())
ci=data.get('column_info',{})
print('column_info keys',ci.keys())
for sec in ['bus','gen','branch','gencost']:
    if sec in ci:
        print('\n',sec,'columns:')
        cols=ci[sec]
        # cols might be list of dicts or list of strings
        if isinstance(cols,list):
            for i,c in enumerate(cols):
                if isinstance(c,dict):
                    name=c.get('name') or c.get('column') or str(c)
                    print(i,name)
                else:
                    print(i,c)
        else:
            print(cols)
