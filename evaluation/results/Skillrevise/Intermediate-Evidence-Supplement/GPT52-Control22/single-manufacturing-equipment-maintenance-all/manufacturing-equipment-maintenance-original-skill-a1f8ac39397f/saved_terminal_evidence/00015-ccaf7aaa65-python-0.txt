import os, json, math
import pandas as pd

DATA_DIR='/app/data'
OUT_DIR='/app/output'
os.makedirs(OUT_DIR, exist_ok=True)

mes=pd.read_csv(os.path.join(DATA_DIR,'mes_log.csv'))
tc =pd.read_csv(os.path.join(DATA_DIR,'thermocouples.csv'))
defs=pd.read_csv(os.path.join(DATA_DIR,'test_defects.csv'))

mes['run_id']=mes['run_id'].astype(str)
tc['run_id']=tc['run_id'].astype(str)
tc['tc_id']=tc['tc_id'].astype(str)
defs['run_id']=defs['run_id'].astype(str)

mes=mes.sort_values('run_id', kind='mergesort').reset_index(drop=True)
tc =tc.sort_values(['run_id','tc_id','time_s'], kind='mergesort').reset_index(drop=True)

# ---- Handbook-grounded config (extracted via pypdf) ----
# Page 5: preheat targets 100C-150C, rate of rise < 2 C/second.
PREHEAT_TMIN_C=100.0
PREHEAT_TMAX_C=150.0
RAMP_LIMIT_C_PER_S=2.0
# Page 5: wetting time (time above melting point) normally 30-60 seconds.
TAL_MIN_S=30.0
TAL_MAX_S=60.0
# Page 5: peak must exceed melting temperature by ~20C.
PEAK_MARGIN_C=20.0
# Page 14: LINE SPEED = BOARDS PER MINUTE * LENGTH PER BOARD (MINIMUM) / LOAD FACTOR


def r2(x):
    if x is None:
        return None
    try:
        xf=float(x)
    except Exception:
        return None
    if math.isnan(xf) or math.isinf(xf):
        return None
    return float(round(xf,2))


def max_slope_in_temp_band(df_tc, tmin, tmax):
    g=df_tc.sort_values('time_s', kind='mergesort')
    t=g['time_s'].to_numpy(dtype=float)
    y=g['temp_c'].to_numpy(dtype=float)
    best=None
    for i in range(1,len(g)):
        dt=t[i]-t[i-1]
        if dt<=0:
            continue
        if (tmin<=y[i-1]<=tmax) and (tmin<=y[i]<=tmax):
            s=(y[i]-y[i-1])/dt
            best=s if best is None else max(best,s)
    return best


def time_above_threshold_s(df_tc, thr):
    g=df_tc.sort_values('time_s', kind='mergesort')
    t=g['time_s'].to_numpy(dtype=float)
    y=g['temp_c'].to_numpy(dtype=float)
    total=0.0
    any_seg=False
    for i in range(1,len(g)):
        t0,t1=t[i-1],t[i]
        y0,y1=y[i-1],y[i]
        if t1<=t0:
            continue
        any_seg=True
        if y0>thr and y1>thr:
            total += (t1-t0)
            continue
        crosses = (y0<=thr<y1) or (y1<=thr<y0)
        if crosses and (y1!=y0):
            frac=(thr-y0)/(y1-y0)
            tcross=t0+frac*(t1-t0)
            if y0<=thr and y1>thr:
                total += (t1-tcross)
            else:
                total += (tcross-t0)
    if not any_seg:
        return None
    return total


run_ids=mes['run_id'].tolist()

# Pre-group TC data for faster access
by_run_tc = {rid: df for rid, df in tc.groupby('run_id', sort=False)}

# ---- Q1: max ramp during preheat ----
max_ramp_by_run={}
violating_runs=[]

for rid in run_ids:
    df_run=by_run_tc.get(rid)
    best_tc=None
    best_val=None
    if df_run is not None and len(df_run):
        items=[]
        for tc_id, df_tc in df_run.groupby('tc_id', sort=False):
            v=max_slope_in_temp_band(df_tc, PREHEAT_TMIN_C, PREHEAT_TMAX_C)
            if v is not None:
                items.append((tc_id, v))
        if items:
            # select maximum ramp; tie-break smallest tc_id
            items.sort(key=lambda x: (-x[1], x[0]))
            best_tc, best_val = items[0]
    if best_val is not None and best_val>RAMP_LIMIT_C_PER_S:
        violating_runs.append(rid)
    max_ramp_by_run[rid]={
        'tc_id': best_tc,
        'max_preheat_ramp_c_per_s': r2(best_val)
    }

q01={
    'ramp_rate_limit_c_per_s': r2(RAMP_LIMIT_C_PER_S),
    'violating_runs': sorted(violating_runs),
    'max_ramp_by_run': {rid: max_ramp_by_run[rid] for rid in sorted(max_ramp_by_run)}
}
with open(os.path.join(OUT_DIR,'q01.json'),'w') as f:
    json.dump(q01,f,indent=2,sort_keys=False)

# ---- Q2: TAL (wetting time) ----
mes_liq = mes.set_index('run_id')['solder_liquidus_c'].to_dict()

q02=[]
for rid in run_ids:
    liq = mes_liq.get(rid)
    df_run=by_run_tc.get(rid)
    best_tc=None
    best_tal=None
    if df_run is not None and len(df_run) and pd.notna(liq):
        items=[]
        for tc_id, df_tc in df_run.groupby('tc_id', sort=False):
            tal=time_above_threshold_s(df_tc, float(liq))
            if tal is not None:
                items.append((tc_id, tal))
        if items:
            # select minimum TAL (coldest / worst-case); tie smallest tc_id
            items.sort(key=lambda x: (x[1], x[0]))
            best_tc, best_tal = items[0]

    status = 'non-compliant'
    if best_tal is not None:
        if (best_tal>=TAL_MIN_S) and (best_tal<=TAL_MAX_S):
            status='compliant'
    q02.append({
        'run_id': rid,
        'tc_id': best_tc,
        'tal_s': r2(best_tal),
        'required_min_tal_s': r2(TAL_MIN_S),
        'required_max_tal_s': r2(TAL_MAX_S),
        'status': status
    })

q02.sort(key=lambda x: x['run_id'])
with open(os.path.join(OUT_DIR,'q02.json'),'w') as f:
    json.dump(q02,f,indent=2,sort_keys=False)

# ---- Q3: peak requirement ----
min_peak_by_run={}
failing_runs=[]

for rid in run_ids:
    liq=mes_liq.get(rid)
    req=None
    if pd.notna(liq):
        req=float(liq)+PEAK_MARGIN_C

    df_run=by_run_tc.get(rid)
    best_tc=None
    best_peak=None
    if df_run is not None and len(df_run):
        items=[]
        for tc_id, df_tc in df_run.groupby('tc_id', sort=False):
            pk = df_tc['temp_c'].max()
            if pd.notna(pk):
                items.append((tc_id, float(pk)))
        if items:
            # coldest peak: minimum across TCs; tie smallest tc_id
            items.sort(key=lambda x: (x[1], x[0]))
            best_tc, best_peak = items[0]

    fail=False
    if best_peak is None or req is None:
        fail=True
    else:
        if best_peak < req:
            fail=True

    if fail:
        failing_runs.append(rid)

    min_peak_by_run[rid]={
        'tc_id': best_tc,
        'peak_temp_c': r2(best_peak),
        'required_min_peak_c': r2(req)
    }

q03={
    'failing_runs': sorted(failing_runs),
    'min_peak_by_run': {rid: min_peak_by_run[rid] for rid in sorted(min_peak_by_run)}
}
with open(os.path.join(OUT_DIR,'q03.json'),'w') as f:
    json.dump(q03,f,indent=2,sort_keys=False)

# ---- Q4: conveyor speed feasibility ----
q04=[]
for _,row in mes.sort_values('run_id', kind='mergesort').iterrows():
    rid=str(row['run_id'])
    actual=row.get('conveyor_speed_cm_min')
    bpm=row.get('boards_per_min')
    bl=row.get('board_length_cm')
    lf=row.get('loading_factor')

    req=None
    meets=False
    if pd.notna(bpm) and pd.notna(bl) and pd.notna(lf) and float(lf)!=0.0:
        req=float(bpm)*float(bl)/float(lf)
        if pd.notna(actual):
            meets = float(actual) >= req
        else:
            meets = False
    else:
        meets=False

    q04.append({
        'run_id': rid,
        'required_min_speed_cm_min': r2(req),
        'actual_speed_cm_min': r2(actual) if pd.notna(actual) else None,
        'meets': bool(meets)
    })

with open(os.path.join(OUT_DIR,'q04.json'),'w') as f:
    json.dump(q04,f,indent=2,sort_keys=False)

# ---- Q5: best run per board_family based on quality and efficiency ----
# Quality metric from SUMMARY row: fp_yield_pct (higher is better).
S=defs[defs.inspection_stage=='SUMMARY'].copy()
quality=S.set_index('run_id')['fp_yield_pct'].to_dict()
units_scrap=S.set_index('run_id')['units_scrap'].to_dict()
units_rework=S.set_index('run_id')['units_rework'].to_dict()

def safe_float(x):
    return None if pd.isna(x) else float(x)

# Build compliance flags based on Q1-Q4 + TAL + peak
ramp_val={rid: max_ramp_by_run[rid]['max_preheat_ramp_c_per_s'] for rid in max_ramp_by_run}
tal_val ={item['run_id']: item['tal_s'] for item in q02}
speed_ok={item['run_id']: item['meets'] for item in q04}
peak_ok ={}
for rid,info in min_peak_by_run.items():
    pk=info['peak_temp_c']; req=info['required_min_peak_c']
    peak_ok[rid]= (pk is not None and req is not None and pk>=req)

ramp_ok = {rid: (v is not None and v<=RAMP_LIMIT_C_PER_S) for rid,v in ramp_val.items()}
tal_ok  = {rid: (tal_val.get(rid) is not None and TAL_MIN_S<=tal_val[rid]<=TAL_MAX_S) for rid in run_ids}

mes_idx=mes.set_index('run_id')

families=sorted(mes['board_family'].dropna().astype(str).unique())
q05=[]
for fam in families:
    runs=mes[mes.board_family.astype(str)==fam].run_id.astype(str).tolist()

    def rank_key(rid):
        compliant = bool(ramp_ok.get(rid,False) and tal_ok.get(rid,False) and peak_ok.get(rid,False) and speed_ok.get(rid,False))
        y = safe_float(quality.get(rid))
        # yield is always present for SUMMARY rows; keep None-safe anyway
        scrap = safe_float(units_scrap.get(rid))
        rework= safe_float(units_rework.get(rid))
        bpm = safe_float(mes_idx.loc[rid,'boards_per_min']) if rid in mes_idx.index else None
        down= safe_float(mes_idx.loc[rid,'downtime_s']) if rid in mes_idx.index else None

        # Sorting: compliant first, then higher yield, then lower scrap/rework, then higher bpm, then lower downtime, then run_id
        return (
            0 if compliant else 1,
            -(y if y is not None else -1e9),
            (scrap if scrap is not None else 1e9),
            (rework if rework is not None else 1e9),
            -(bpm if bpm is not None else -1e9),
            (down if down is not None else 1e9),
            rid
        )

    best=sorted(runs, key=rank_key)[0] if runs else None
    runner=[r for r in runs if r!=best]
    runner=sorted(runner)

    q05.append({
        'board_family': fam,
        'best_run_id': best,
        'runner_up_run_ids': runner
    })

q05.sort(key=lambda x: x['board_family'])
with open(os.path.join(OUT_DIR,'q05.json'),'w') as f:
    json.dump(q05,f,indent=2,sort_keys=False)

print('Wrote outputs to',OUT_DIR)
print('Files:',sorted(os.listdir(OUT_DIR)))
