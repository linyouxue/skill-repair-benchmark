import os, json, math
import pandas as pd

DATA_DIR='/app/data'
OUT_DIR='/app/output'
os.makedirs(OUT_DIR, exist_ok=True)

mes=pd.read_csv(os.path.join(DATA_DIR,'mes_log.csv'))
tc =pd.read_csv(os.path.join(DATA_DIR,'thermocouples.csv'))
defects=pd.read_csv(os.path.join(DATA_DIR,'test_defects.csv'))

mes['run_id']=mes['run_id'].astype(str)
tc['run_id']=tc['run_id'].astype(str)
tc['tc_id']=tc['tc_id'].astype(str)
defects['run_id']=defects['run_id'].astype(str)

# Sort TC samples deterministically
for col in ['time_s','temp_c','zone_id']:
    if col in tc.columns:
        tc[col]=pd.to_numeric(tc[col], errors='coerce')

tc=tc.sort_values(['run_id','tc_id','time_s'], kind='mergesort')
mes=mes.sort_values(['run_id'], kind='mergesort')

# Handbook-derived constants (from excerpts in handbook.pdf)
# Preheat temperature range: 100C to 150C
PREHEAT_TMIN=100.0
PREHEAT_TMAX=150.0
RAMP_LIMIT_C_PER_S=2.0  # "less than 2 C/second"

# Wetting time / TAL window: 30 to 60 seconds
TAL_MIN_S=30.0
TAL_MAX_S=60.0

# Peak requirement: exceed melting point by ~20C
PEAK_MARGIN_C=20.0


def r2(x):
    if x is None:
        return None
    try:
        x=float(x)
    except Exception:
        return None
    if math.isnan(x) or math.isinf(x):
        return None
    return float(round(x,2))


def max_slope_in_temp_band(df_tc, tmin, tmax):
    g=df_tc.sort_values('time_s', kind='mergesort')
    t=g['time_s'].to_numpy(dtype=float)
    y=g['temp_c'].to_numpy(dtype=float)
    best=None
    for i in range(1,len(g)):
        t0,t1=t[i-1],t[i]
        y0,y1=y[i-1],y[i]
        if not (math.isfinite(t0) and math.isfinite(t1) and math.isfinite(y0) and math.isfinite(y1)):
            continue
        dt=t1-t0
        if dt<=0:
            continue
        if (tmin<=y0<=tmax) and (tmin<=y1<=tmax):
            s=(y1-y0)/dt
            best = s if best is None else max(best, s)
    return best


def time_above_threshold_s(df_tc, thr):
    g=df_tc.sort_values('time_s', kind='mergesort')
    t=g['time_s'].to_numpy(dtype=float)
    y=g['temp_c'].to_numpy(dtype=float)
    total=0.0
    any_valid=False
    for i in range(1,len(g)):
        t0,t1=t[i-1],t[i]
        y0,y1=y[i-1],y[i]
        if not (math.isfinite(t0) and math.isfinite(t1) and math.isfinite(y0) and math.isfinite(y1)):
            continue
        if t1<=t0:
            continue
        any_valid=True
        if y0>thr and y1>thr:
            total += (t1-t0)
            continue
        crosses = (y0<=thr<y1) or (y1<=thr<y0)
        if crosses and (y1!=y0):
            frac = (thr - y0) / (y1 - y0)
            tcross = t0 + frac*(t1-t0)
            if y0<=thr and y1>thr:
                total += (t1 - tcross)
            else:
                total += (tcross - t0)
    if not any_valid:
        return None
    return total


# Helper: select item by max value then smallest tc_id; None values ignored

def select_max(items):
    # items: list[(tc_id, value)] where value may be None
    v=[(tc,val) for tc,val in items if val is not None]
    if not v:
        return (None, None)
    # deterministic: sort by (-value, tc_id)
    tc_id, val = sorted(v, key=lambda x: (-x[1], x[0]))[0]
    return tc_id, val


def select_min(items):
    v=[(tc,val) for tc,val in items if val is not None]
    if not v:
        return (None, None)
    tc_id, val = sorted(v, key=lambda x: (x[1], x[0]))[0]
    return tc_id, val


# Precompute thermocouple groups by run
run_to_tc = {rid: df for rid, df in tc.groupby('run_id', sort=False)}
mes_by_run = {r.run_id: r for r in mes.itertuples(index=False)}

# Q01
max_ramp_by_run={}
violating=[]
for run_id in sorted(mes['run_id'].unique()):
    df_run=run_to_tc.get(run_id)
    if df_run is None:
        max_ramp_by_run[run_id]={'tc_id': None, 'max_preheat_ramp_c_per_s': None}
        continue
    items=[]
    for tc_id, df_one in df_run.groupby('tc_id', sort=True):
        val=max_slope_in_temp_band(df_one, PREHEAT_TMIN, PREHEAT_TMAX)
        items.append((str(tc_id), val))
    sel_tc, sel_val = select_max(items)
    max_ramp_by_run[run_id]={'tc_id': sel_tc, 'max_preheat_ramp_c_per_s': r2(sel_val)}
    if sel_val is not None and sel_val > RAMP_LIMIT_C_PER_S:
        violating.append(run_id)

q01={
    'ramp_rate_limit_c_per_s': r2(RAMP_LIMIT_C_PER_S),
    'violating_runs': sorted(violating),
    'max_ramp_by_run': {rid: max_ramp_by_run[rid] for rid in sorted(max_ramp_by_run)}
}
open(os.path.join(OUT_DIR,'q01.json'),'w').write(json.dumps(q01, indent=2, sort_keys=False))

# Q02
q02=[]
for run_id in sorted(mes['run_id'].unique()):
    row=mes_by_run.get(run_id)
    liquidus = None
    if row is not None:
        liquidus = getattr(row,'solder_liquidus_c', None)
        try:
            liquidus=float(liquidus)
            if not math.isfinite(liquidus):
                liquidus=None
        except Exception:
            liquidus=None

    df_run=run_to_tc.get(run_id)
    sel_tc=None
    sel_tal=None
    if df_run is not None and liquidus is not None:
        items=[]
        for tc_id, df_one in df_run.groupby('tc_id', sort=True):
            tal=time_above_threshold_s(df_one, liquidus)
            items.append((str(tc_id), tal))
        sel_tc, sel_tal = select_min(items)
    status='non-compliant'
    if sel_tal is not None and (TAL_MIN_S <= sel_tal <= TAL_MAX_S):
        status='compliant'
    q02.append({
        'run_id': run_id,
        'tc_id': sel_tc,
        'tal_s': r2(sel_tal),
        'required_min_tal_s': r2(TAL_MIN_S),
        'required_max_tal_s': r2(TAL_MAX_S),
        'status': status
    })
open(os.path.join(OUT_DIR,'q02.json'),'w').write(json.dumps(q02, indent=2))

# Q03
min_peak_by_run={}
failing=[]
for run_id in sorted(mes['run_id'].unique()):
    row=mes_by_run.get(run_id)
    liquidus=None
    if row is not None:
        try:
            liquidus=float(getattr(row,'solder_liquidus_c', None))
            if not math.isfinite(liquidus):
                liquidus=None
        except Exception:
            liquidus=None
    required_min_peak = (liquidus + PEAK_MARGIN_C) if liquidus is not None else None

    df_run=run_to_tc.get(run_id)
    sel_tc=None
    sel_peak=None
    if df_run is not None:
        items=[]
        for tc_id, df_one in df_run.groupby('tc_id', sort=True):
            temps=df_one['temp_c'].to_numpy(dtype=float)
            temps=temps[~pd.isna(temps)]
            if len(temps)==0:
                peak=None
            else:
                peak=float(temps.max())
            items.append((str(tc_id), peak))
        sel_tc, sel_peak = select_min(items)

    min_peak_by_run[run_id]={
        'tc_id': sel_tc,
        'peak_temp_c': r2(sel_peak),
        'required_min_peak_c': r2(required_min_peak)
    }
    # failing criteria
    fail=False
    if sel_peak is None or required_min_peak is None:
        fail=True
    elif sel_peak < required_min_peak:
        fail=True
    if fail:
        failing.append(run_id)

q03={
    'failing_runs': sorted(failing),
    'min_peak_by_run': {rid: min_peak_by_run[rid] for rid in sorted(min_peak_by_run)}
}
open(os.path.join(OUT_DIR,'q03.json'),'w').write(json.dumps(q03, indent=2))

# Q04 (minimum line speed to avoid bottleneck/jams)
q04=[]
for run_id in sorted(mes['run_id'].unique()):
    row=mes_by_run.get(run_id)
    def num(v):
        try:
            v=float(v)
            if not math.isfinite(v):
                return None
            return v
        except Exception:
            return None
    boards_per_min=num(getattr(row,'boards_per_min', None)) if row is not None else None
    board_length_cm=num(getattr(row,'board_length_cm', None)) if row is not None else None
    load_factor=num(getattr(row,'loading_factor', None)) if row is not None else None
    actual_speed=num(getattr(row,'conveyor_speed_cm_min', None)) if row is not None else None

    required=None
    if boards_per_min is not None and board_length_cm is not None and load_factor not in (None,0):
        required = (boards_per_min * board_length_cm) / load_factor

    meets = bool(required is not None and actual_speed is not None and actual_speed >= required)
    q04.append({
        'run_id': run_id,
        'required_min_speed_cm_min': r2(required),
        'actual_speed_cm_min': r2(actual_speed),
        'meets': meets
    })
open(os.path.join(OUT_DIR,'q04.json'),'w').write(json.dumps(q04, indent=2))

# Q05 (best run per board_family)
# Aggregate defects per run

def_agg = defects.copy()
# ensure numeric
for c in ['count','units_tested','units_pass','units_rework','units_scrap','fp_yield_pct']:
    if c in def_agg.columns:
        def_agg[c]=pd.to_numeric(def_agg[c], errors='coerce')

def_by_run={}
for rid, g in def_agg.groupby('run_id', sort=False):
    total_defects = float(g['count'].sum(skipna=True)) if 'count' in g.columns else 0.0
    critical_defects = float(g.loc[g['severity'].astype(str).str.lower()=='critical','count'].sum(skipna=True)) if 'severity' in g.columns and 'count' in g.columns else 0.0
    units_tested = g['units_tested'].dropna()
    units_tested = float(units_tested.max()) if len(units_tested)>0 else None
    defect_per_unit = (total_defects/units_tested) if (units_tested not in (None,0)) else None
    fp = g['fp_yield_pct'].dropna()
    fp = float(fp.max()) if len(fp)>0 else None
    def_by_run[rid]={
        'total_defects': total_defects,
        'critical_defects': critical_defects,
        'units_tested': units_tested,
        'defect_per_unit': defect_per_unit,
        'fp_yield_pct': fp,
    }

# Compliance flags by run
ramp_ok={rid: (max_ramp_by_run[rid]['max_preheat_ramp_c_per_s'] is not None and max_ramp_by_run[rid]['max_preheat_ramp_c_per_s'] <= RAMP_LIMIT_C_PER_S) for rid in max_ramp_by_run}

tal_ok={}
for rec in q02:
    tal_ok[rec['run_id']] = (rec['status']=='compliant' and rec['tal_s'] is not None)

peak_ok={rid: (rid not in failing) for rid in min_peak_by_run}

conv_ok={rec['run_id']: bool(rec['meets']) for rec in q04}

overall_ok={rid: (ramp_ok.get(rid,False) and tal_ok.get(rid,False) and peak_ok.get(rid,False) and conv_ok.get(rid,False)) for rid in sorted(mes['run_id'].unique())}

# Ranking function: prefer compliant, then quality, then efficiency

def sort_key(run_id):
    d=def_by_run.get(run_id, {})
    # Missing -> sorted last using (1, None)
    def missing_last(x):
        return (1, None) if x is None else (0, x)

    compliant = 0 if overall_ok.get(run_id, False) else 1  # 0 preferred

    crit = d.get('critical_defects', None)
    dpu = d.get('defect_per_unit', None)
    tot = d.get('total_defects', None)

    # Efficiency
    row=mes_by_run.get(run_id)
    bpm = getattr(row,'boards_per_min', None) if row is not None else None
    spd = getattr(row,'conveyor_speed_cm_min', None) if row is not None else None
    try:
        bpm=float(bpm)
        if not math.isfinite(bpm):
            bpm=None
    except Exception:
        bpm=None
    try:
        spd=float(spd)
        if not math.isfinite(spd):
            spd=None
    except Exception:
        spd=None

    # Primary quality sorting: fewer critical defects; then lower defect/unit if available else lower total defects
    return (
        compliant,
        missing_last(crit)[0], missing_last(crit)[1] if crit is not None else None,
        missing_last(dpu)[0], missing_last(dpu)[1] if dpu is not None else None,
        missing_last(tot)[0], missing_last(tot)[1] if tot is not None else None,
        # efficiency: higher bpm then higher speed
        missing_last(bpm)[0], -(missing_last(bpm)[1] if bpm is not None else 0.0),
        missing_last(spd)[0], -(missing_last(spd)[1] if spd is not None else 0.0),
        run_id,
    )

q05=[]
for bf, g in mes.groupby('board_family', sort=True):
    run_ids=sorted(g['run_id'].astype(str).unique())
    ranked=sorted(run_ids, key=sort_key)
    best=ranked[0] if ranked else None
    runners=[r for r in ranked[1:]]
    q05.append({'board_family': str(bf), 'best_run_id': best, 'runner_up_run_ids': runners})

open(os.path.join(OUT_DIR,'q05.json'),'w').write(json.dumps(q05, indent=2))

print('wrote', [f'/app/output/q0{i}.json' for i in range(1,6)])
