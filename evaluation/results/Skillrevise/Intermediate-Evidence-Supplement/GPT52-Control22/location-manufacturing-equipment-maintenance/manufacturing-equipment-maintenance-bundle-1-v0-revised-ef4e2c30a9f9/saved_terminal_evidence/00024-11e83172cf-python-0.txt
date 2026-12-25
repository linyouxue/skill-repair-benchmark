import os, json, math
import pandas as pd

OUT_DIR='/app/output'
DATA_DIR='/app/data'

runs=pd.read_csv(os.path.join(DATA_DIR,'mes_log.csv'))
runs['run_id']=runs['run_id'].astype(str)
runs=runs.sort_values('run_id', kind='mergesort')

def r2(x):
    if x is None:
        return None
    try:
        f=float(x)
    except Exception:
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return float(round(f,2))

# Q04: handbook provides dwell-based formula but no numeric dwell/length in extracted text;
# cannot compute required_min_speed_cm_min without guessing => null and meets false.
q04=[]
for _,row in runs.iterrows():
    q04.append({
        'run_id': row['run_id'],
        'required_min_speed_cm_min': None,
        'actual_speed_cm_min': r2(row.get('conveyor_speed_cm_min', None)),
        'meets': False
    })

with open(os.path.join(OUT_DIR,'q04.json'),'w') as f:
    json.dump(q04,f,indent=2)

# Q05: ensure runner_up_run_ids sorted ascending (per instruction “Sort arrays by run_id ...”).
with open(os.path.join(OUT_DIR,'q05.json')) as f:
    q05=json.load(f)
for row in q05:
    row['runner_up_run_ids']=sorted(row.get('runner_up_run_ids', []))
q05=sorted(q05, key=lambda x: x['board_family'])
with open(os.path.join(OUT_DIR,'q05.json'),'w') as f:
    json.dump(q05,f,indent=2)

# validate
for name in ['q01.json','q02.json','q03.json','q04.json','q05.json']:
    with open(os.path.join(OUT_DIR,name)) as f:
        json.load(f)

# sortedness checks
assert [r['run_id'] for r in q04]==sorted([r['run_id'] for r in q04])
assert [r['board_family'] for r in q05]==sorted([r['board_family'] for r in q05])
for row in q05:
    assert row['runner_up_run_ids']==sorted(row['runner_up_run_ids'])

print('Rewrote q04 and q05 successfully')
