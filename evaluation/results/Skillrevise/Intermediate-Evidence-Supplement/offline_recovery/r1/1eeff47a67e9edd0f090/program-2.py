import json
path='/app/output/q05.json'
data=json.load(open(path))
for rec in data:
    rec['runner_up_run_ids']=sorted(rec.get('runner_up_run_ids') or [])
open(path,'w').write(json.dumps(data, indent=2))
print('rewrote',path)
