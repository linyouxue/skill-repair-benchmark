import os, re, json, math
import pandas as pd
from pypdf import PdfReader

DATA_DIR='/app/data'
OUT_DIR='/app/output'
os.makedirs(OUT_DIR, exist_ok=True)

# ---------- helpers ----------

def r2(x):
    if x is None:
        return None
    try:
        xf=float(x)
    except Exception:
        return None
    if math.isnan(xf) or math.isinf(xf):
        return None
    return float(round(xf, 2))

def time_above_threshold_s(df_tc, thr):
    g=df_tc.sort_values('time_s')
    t=g['time_s'].to_numpy(dtype=float)
    y=g['temp_c'].to_numpy(dtype=float)
    total=0.0
    for i in range(1, len(g)):
        t0,t1=t[i-1],t[i]
        y0,y1=y[i-1],y[i]
        if t1<=t0:
            continue
        if y0>thr and y1>thr:
            total += (t1-t0)
            continue
        crosses=(y0<=thr<y1) or (y1<=thr<y0)
        if crosses and (y1!=y0):
            frac=(thr-y0)/(y1-y0)
            tcross=t0 + frac*(t1-t0)
            if y0<=thr and y1>thr:
                total += (t1-tcross)
            else:
                total += (tcross-t0)
    return total

def max_slope_in_temp_band(df_tc, tmin, tmax):
    g=df_tc.sort_values('time_s')
    t=g['time_s'].to_numpy(dtype=float)
    y=g['temp_c'].to_numpy(dtype=float)
    best=None
    for i in range(1, len(g)):
        dt=t[i]-t[i-1]
        if dt<=0:
            continue
        if (tmin <= y[i-1] <= tmax) and (tmin <= y[i] <= tmax):
            s=(y[i]-y[i-1])/dt
            best = s if best is None else max(best, s)
    return best

# ---------- load inputs ----------
runs=pd.read_csv(os.path.join(DATA_DIR,'mes_log.csv'))
tc=pd.read_csv(os.path.join(DATA_DIR,'thermocouples.csv'))
defects=pd.read_csv(os.path.join(DATA_DIR,'test_defects.csv'))

runs['run_id']=runs['run_id'].astype(str)
tc['run_id']=tc['run_id'].astype(str)
tc['tc_id']=tc['tc_id'].astype(str)

runs=runs.sort_values(['run_id'], kind='mergesort')
tc=tc.sort_values(['run_id','tc_id','time_s'], kind='mergesort')

# ---------- handbook parsing ----------
r=PdfReader(os.path.join(DATA_DIR,'handbook.pdf'))
handbook='\n'.join([(p.extract_text() or '') for p in r.pages])
handbook_clean=re.sub(r'\s+',' ',handbook)

# Preheat temp band: from sentence "... preheat section ... generally between 100°C to 150°C"
preheat_tmin=preheat_tmax=None
m=re.search(r'preheat\s+section.{0,400}?between\s*(\d+(?:\.\d+)?)\s*\u00b0?\s*C\s*to\s*(\d+(?:\.\d+)?)\s*\u00b0?\s*C', handbook_clean, re.I)
if m:
    preheat_tmin=float(m.group(1)); preheat_tmax=float(m.group(2))

# Ramp limit: "less than 2°C/second" (quote character sometimes present)
ramp_limit=None
m=re.search(r'less\s+than\s*(\d+(?:\.\d+)?)\s*[^\dA-Za-z]{0,8}\s*C\s*/\s*second', handbook_clean, re.I)
if m:
    ramp_limit=float(m.group(1))

# TAL requirement via wetting time: "normally 30 to 60 seconds"
tal_min=tal_max=None
m=re.search(r'wetting\s+time.{0,250}?normally\s*(\d+(?:\.\d+)?)\s*(?:to|-)\s*(\d+(?:\.\d+)?)\s*seconds', handbook_clean, re.I)
if m:
    tal_min=float(m.group(1)); tal_max=float(m.group(2))

# Peak requirement: not extractable reliably from this handbook text
required_min_peak=None

# ---------- Q01 ----------
q01_max_by_run={}
violating=[]
for run_id in runs['run_id'].tolist():
    df_run=tc[tc['run_id']==run_id]
    if df_run.empty or preheat_tmin is None or preheat_tmax is None:
        q01_max_by_run[run_id]={'tc_id': None, 'max_preheat_ramp_c_per_s': None}
        continue
    # handbook doesn't specify representative TC; use worst-case ramp (maximum) across TCs
    best_val=None
    best_tc=None
    for tc_id, g in df_run.groupby('tc_id', sort=True):
        val=max_slope_in_temp_band(g, preheat_tmin, preheat_tmax)
        if val is None:
            continue
        if (best_val is None) or (val>best_val) or (val==best_val and str(tc_id)<str(best_tc)):
            best_val=val
            best_tc=str(tc_id)

    q01_max_by_run[run_id]={'tc_id': best_tc, 'max_preheat_ramp_c_per_s': r2(best_val)}
    if ramp_limit is not None and best_val is not None and best_val > ramp_limit:
        violating.append(run_id)

q01={
    'ramp_rate_limit_c_per_s': r2(ramp_limit),
    'violating_runs': sorted(violating),
    'max_ramp_by_run': {k: q01_max_by_run[k] for k in sorted(q01_max_by_run.keys())}
}

# ---------- Q02 ----------
run_liquidus = runs.set_index('run_id')['solder_liquidus_c'].to_dict()
q02=[]
for run_id in sorted(runs['run_id'].tolist()):
    thr=run_liquidus.get(run_id, None)
    thr=None if (thr is None or (isinstance(thr,float) and math.isnan(thr))) else float(thr)
    df_run=tc[tc['run_id']==run_id]
    if df_run.empty or thr is None:
        q02.append({'run_id': run_id,'tc_id': None,'tal_s': None,'required_min_tal_s': r2(tal_min),'required_max_tal_s': r2(tal_max),'status':'non-compliant'})
        continue

    tal_by_tc=[]
    for tc_id, g in df_run.groupby('tc_id', sort=True):
        tal_by_tc.append((str(tc_id), time_above_threshold_s(g, thr)))

    # compliance: all tc within range when both bounds exist
    status='non-compliant'
    if tal_min is not None and tal_max is not None:
        ok_all=all((tal is not None and tal_min <= tal <= tal_max) for _,tal in tal_by_tc)
        status='compliant' if ok_all else 'non-compliant'

    # representative tc: conservative
    chosen_tc, chosen_tal = min(tal_by_tc, key=lambda x: (x[1], x[0]))
    if tal_min is not None and any(t < tal_min for _,t in tal_by_tc):
        chosen_tc, chosen_tal = min(tal_by_tc, key=lambda x: (x[1], x[0]))
    elif tal_max is not None and any(t > tal_max for _,t in tal_by_tc):
        max_val=max(t for _,t in tal_by_tc)
        chosen_tc, chosen_tal = min([(tcid,t) for tcid,t in tal_by_tc if t==max_val], key=lambda x: x[0])

    q02.append({'run_id': run_id,'tc_id': chosen_tc,'tal_s': r2(chosen_tal),'required_min_tal_s': r2(tal_min),'required_max_tal_s': r2(tal_max),'status': status})

# ---------- Q03 ----------
q03_min_by_run={}
q03_failing=[]
for run_id in sorted(runs['run_id'].tolist()):
    df_run=tc[tc['run_id']==run_id]
    if df_run.empty:
        q03_min_by_run[run_id]={'tc_id': None,'peak_temp_c': None,'required_min_peak_c': r2(required_min_peak)}
        q03_failing.append(run_id)
        continue

    peaks=[]
    for tc_id, g in df_run.groupby('tc_id', sort=True):
        peak=float(g['temp_c'].max())
        if not (math.isnan(peak) or math.isinf(peak)):
            peaks.append((str(tc_id), peak))

    if not peaks:
        q03_min_by_run[run_id]={'tc_id': None,'peak_temp_c': None,'required_min_peak_c': r2(required_min_peak)}
        q03_failing.append(run_id)
        continue

    tc_id_min, peak_min = min(peaks, key=lambda x: (x[1], x[0]))
    q03_min_by_run[run_id]={'tc_id': tc_id_min,'peak_temp_c': r2(peak_min),'required_min_peak_c': r2(required_min_peak)}

q03={'failing_runs': sorted(set(q03_failing)), 'min_peak_by_run': {k: q03_min_by_run[k] for k in sorted(q03_min_by_run.keys())}}

# ---------- Q04 ----------
# From handbook: LINE SPEED = BOARDS PER MINUTE x LENGTH PER BOARD (MINIMUM) / LOAD FACTOR
q04=[]
for _,row in runs.sort_values('run_id', kind='mergesort').iterrows():
    run_id=row['run_id']

    def to_num(v):
        try:
            f=float(v)
        except Exception:
            return None
        if math.isnan(f) or math.isinf(f):
            return None
        return f

    bpm=to_num(row.get('boards_per_min', None))
    bl=to_num(row.get('board_length_cm', None))
    lf=to_num(row.get('loading_factor', None))
    actual=to_num(row.get('conveyor_speed_cm_min', None))

    required=None
    if bpm is not None and bl is not None and lf not in (None,0.0):
        required=(bpm*bl)/lf

    meets=bool(required is not None and actual is not None and actual >= required)

    q04.append({'run_id': run_id,'required_min_speed_cm_min': r2(required),'actual_speed_cm_min': r2(actual),'meets': meets})

# ---------- Q05 ----------
def_summary = defects[(defects['inspection_stage']=='SUMMARY') & (defects['defect_type']=='yield_summary')].copy()
def_summary['run_id']=def_summary['run_id'].astype(str)
def_summary['fp_yield_pct']=pd.to_numeric(def_summary['fp_yield_pct'], errors='coerce')
quality_by_run=def_summary.groupby('run_id')['fp_yield_pct'].max().to_dict()

rank_df = runs[['run_id','board_family','boards_per_min','downtime_s']].copy()
rank_df['run_id']=rank_df['run_id'].astype(str)
rank_df['board_family']=rank_df['board_family'].astype(str)
rank_df['quality_yield_pct']=rank_df['run_id'].map(quality_by_run)
rank_df['boards_per_min']=pd.to_numeric(rank_df['boards_per_min'], errors='coerce')
rank_df['downtime_s']=pd.to_numeric(rank_df['downtime_s'], errors='coerce')

q05=[]
for bf, g in rank_df.groupby('board_family', sort=True):
    def sort_key(r):
        q=r['quality_yield_pct']
        bpm=r['boards_per_min']
        dt=r['downtime_s']
        qk=float('inf') if pd.isna(q) else -float(q)
        bpmk=float('inf') if pd.isna(bpm) else -float(bpm)
        dtk=float('inf') if pd.isna(dt) else float(dt)
        return (qk,bpmk,dtk,r['run_id'])
    ordered=sorted(g.to_dict('records'), key=sort_key)
    best=ordered[0]['run_id'] if ordered else None
    runner=[r['run_id'] for r in ordered[1:]]
    q05.append({'board_family': bf,'best_run_id': best,'runner_up_run_ids': runner})
q05=sorted(q05, key=lambda x: x['board_family'])

# ---------- write ----------
for name,obj in [('q01.json',q01),('q02.json',q02),('q03.json',q03),('q04.json',q04),('q05.json',q05)]:
    with open(os.path.join(OUT_DIR,name),'w') as f:
        json.dump(obj,f,indent=2)

# ---------- validate ----------

def load(name):
    with open(os.path.join(OUT_DIR,name)) as f:
        return json.load(f)

def assert_sorted(lst, key):
    keys=[key(x) for x in lst]
    assert keys==sorted(keys)

j=load('q01.json')
assert set(j.keys())=={'ramp_rate_limit_c_per_s','violating_runs','max_ramp_by_run'}
assert list(j['max_ramp_by_run'].keys())==sorted(j['max_ramp_by_run'].keys())
assert j['violating_runs']==sorted(j['violating_runs'])

j=load('q02.json')
assert_sorted(j, lambda x: x['run_id'])
for row in j:
    assert row['status'] in ('compliant','non-compliant')

j=load('q03.json')
assert set(j.keys())=={'failing_runs','min_peak_by_run'}
assert j['failing_runs']==sorted(j['failing_runs'])

j=load('q04.json')
assert_sorted(j, lambda x: x['run_id'])
for row in j:
    assert isinstance(row['meets'], bool)

j=load('q05.json')
assert_sorted(j, lambda x: x['board_family'])

print('Parsed preheat band:',preheat_tmin,preheat_tmax,'ramp_limit',ramp_limit,'tal',tal_min,tal_max,'peak_req',required_min_peak)
print('Sample q01 first 3 runs:', list(q01['max_ramp_by_run'].items())[:3])
