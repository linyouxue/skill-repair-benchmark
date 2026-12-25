"""Independent validation of /root/report.json against /root/network.json."""
import json
import math

TOL = 1e-4

with open("/root/network.json") as f:
    net = json.load(f)
with open("/root/report.json") as f:
    rep = json.load(f)

T = net["time_periods"]
demand = [float(x) for x in net["demand"]]
reserve_req = [float(x) for x in net["reserves"]]
thermals = net["thermal_generators"]
renewables = net["renewable_generators"]

th_by_name = {th["name"]: th for th in rep["thermal_generators"]}
rn_by_name = {r["name"]: r for r in rep["renewable_generators"]}

issues = []

# Check all thermal names present
missing_th = set(thermals) - set(th_by_name)
missing_rn = set(renewables) - set(rn_by_name)
if missing_th:
    issues.append(f"missing thermal in report: {missing_th}")
if missing_rn:
    issues.append(f"missing renewable in report: {missing_rn}")

# Per-unit checks
max_pminmax_viol = 0.0
max_ramp_viol = 0.0
max_minup_viol = 0
max_mindn_viol = 0
max_transition_viol = 0
max_startup_offline_viol = 0
mustrun_issues = 0
init_issues = 0
reserve_deliv_viol = 0.0

for name, g in thermals.items():
    th = th_by_name[name]
    pmin = g["power_output_minimum"]
    pmax = g["power_output_maximum"]
    RU = g["ramp_up_limit"]; RD = g["ramp_down_limit"]
    SU = g["ramp_startup_limit"]; SD = g["ramp_shutdown_limit"]
    UT = g["time_up_minimum"]; DT = g["time_down_minimum"]
    u0 = g["unit_on_t0"]; p0 = g["power_output_t0"]
    tu0 = g["time_up_t0"]; td0 = g["time_down_t0"]
    u = th["commitment"]; p = th["production_MW"]; r = th["reserve_MW"]
    v = th["startup"]; w = th["shutdown"]

    for t in range(T):
        if u[t] == 1:
            if p[t] < pmin - TOL:
                max_pminmax_viol = max(max_pminmax_viol, pmin - p[t])
                issues.append(f"{name} t={t+1}: p={p[t]} < pmin={pmin}")
            if p[t] > pmax + TOL:
                max_pminmax_viol = max(max_pminmax_viol, p[t] - pmax)
                issues.append(f"{name} t={t+1}: p={p[t]} > pmax={pmax}")
            if p[t] + r[t] > pmax + TOL:
                issues.append(f"{name} t={t+1}: p+r={p[t]+r[t]} > pmax={pmax}")
            if r[t] > RU + TOL:
                reserve_deliv_viol = max(reserve_deliv_viol, r[t] - RU)
                issues.append(f"{name} t={t+1}: reserve={r[t]} > RU={RU}")
        else:
            if abs(p[t]) > TOL:
                issues.append(f"{name} t={t+1}: p={p[t]} but off")
            if abs(r[t]) > TOL:
                issues.append(f"{name} t={t+1}: r={r[t]} but off")

    # must-run
    if g.get("must_run"):
        if any(x != 1 for x in u):
            mustrun_issues += 1
            issues.append(f"{name} must-run violated")

    # Transition: u[t]-u[t-1]=v[t]-w[t]
    prev_u = u0
    for t in range(T):
        if u[t] - prev_u != v[t] - w[t]:
            max_transition_viol += 1
            issues.append(f"{name} t={t+1}: transition {u[t]}-{prev_u} != {v[t]}-{w[t]}")
        if v[t] + w[t] > 1:
            issues.append(f"{name} t={t+1}: both start and stop")
        prev_u = u[t]

    # Ramping
    prev_u = u0
    prev_p = p0
    for t in range(T):
        up = p[t] + r[t] - prev_p
        if up > RU * prev_u + SU * v[t] + TOL:
            issues.append(f"{name} t={t+1}: ramp-up {up} > {RU*prev_u + SU*v[t]}")
            max_ramp_viol = max(max_ramp_viol, up - (RU * prev_u + SU * v[t]))
        dn = prev_p - p[t]
        if dn > RD * u[t] + SD * w[t] + TOL:
            issues.append(f"{name} t={t+1}: ramp-dn {dn} > {RD*u[t] + SD*w[t]}")
            max_ramp_viol = max(max_ramp_viol, dn - (RD * u[t] + SD * w[t]))
        prev_u = u[t]; prev_p = p[t]

    # Min up/down (rolling windows)
    for t in range(T):
        lo = max(0, t - UT + 1)
        if sum(v[tau] for tau in range(lo, t + 1)) > u[t] + TOL:
            max_minup_viol += 1
            issues.append(f"{name} t={t+1}: min-up window sum > u")
        lo2 = max(0, t - DT + 1)
        if sum(w[tau] for tau in range(lo2, t + 1)) > (1 - u[t]) + TOL:
            max_mindn_viol += 1
            issues.append(f"{name} t={t+1}: min-dn window sum > 1-u")

    # Initial obligations
    if u0 == 1 and tu0 < UT:
        req = UT - tu0
        for t in range(min(T, req)):
            if u[t] != 1:
                init_issues += 1
                issues.append(f"{name} initial min-up violated at t={t+1}")
    if u0 == 0 and td0 < DT:
        req = DT - td0
        for t in range(min(T, req)):
            if u[t] != 0:
                init_issues += 1
                issues.append(f"{name} initial min-dn violated at t={t+1}")

# Renewable limits
for name, g in renewables.items():
    rr = rn_by_name[name]["production_MW"]
    rmin = g["power_output_minimum"]
    rmax = g["power_output_maximum"]
    for t in range(T):
        if rr[t] < rmin[t] - TOL:
            issues.append(f"renewable {name} t={t+1}: {rr[t]} < {rmin[t]}")
        if rr[t] > rmax[t] + TOL:
            issues.append(f"renewable {name} t={t+1}: {rr[t]} > {rmax[t]}")

# Demand balance and reserve
max_dem_viol = 0.0
max_res_short = 0.0
for t in range(T):
    thg = sum(th_by_name[n]["production_MW"][t] for n in thermals)
    rng = sum(rn_by_name[n]["production_MW"][t] for n in renewables)
    sres = sum(th_by_name[n]["reserve_MW"][t] for n in thermals)
    max_dem_viol = max(max_dem_viol, abs(thg + rng - demand[t]))
    max_res_short = max(max_res_short, max(0.0, reserve_req[t] - sres))

# Recompute cost
total_cost = 0.0
for name, g in thermals.items():
    th = th_by_name[name]
    curve = sorted([(pt["mw"], pt["cost"]) for pt in g["piecewise_production"]])
    # interpolate at (production, u=1); when u=0, cost=0
    for t in range(T):
        if th["commitment"][t] == 1:
            x = th["production_MW"][t]
            # Clamp
            if x <= curve[0][0]:
                c = curve[0][1]
            elif x >= curve[-1][0]:
                c = curve[-1][1]
            else:
                c = None
                for (x0, y0), (x1, y1) in zip(curve, curve[1:]):
                    if x0 <= x <= x1:
                        a = (x - x0) / (x1 - x0) if x1 > x0 else 0.0
                        c = y0 + a * (y1 - y0)
                        break
            total_cost += c
    # Startup cost: for each v[t]=1, determine tier by prior offline duration
    tiers = sorted(g["startup"], key=lambda z: z["lag"])
    u0 = g["unit_on_t0"]; td0 = g["time_down_t0"]
    # Track status including t=0
    status = [u0] + th["commitment"]
    for t in range(1, T + 1):
        if th["startup"][t - 1] == 1:
            # Find last shutdown period (going backward)
            # offline_duration = t - last_on_period
            # last_on = max tau<t with status[tau]==1 (status index 0 = t=0)
            last_on = -1
            for tau in range(t - 1, -1, -1):
                if status[tau] == 1:
                    last_on = tau
                    break
            if last_on >= 0:
                offline = t - 1 - last_on
            else:
                # never on in horizon; use initial time_down_t0 + (t-1)
                offline = td0 + (t - 1)
            # Pick highest tier with lag <= offline
            chosen = tiers[0]
            for ti in tiers:
                if ti["lag"] <= offline:
                    chosen = ti
                else:
                    break
            total_cost += chosen["cost"]

print(f"issues: {len(issues)}")
for s in issues[:30]:
    print(" ", s)

print(f"max demand balance violation: {max_dem_viol:.6g}")
print(f"max reserve shortfall:        {max_res_short:.6g}")
print(f"max pmin/pmax violation:      {max_pminmax_viol:.6g}")
print(f"max ramp violation:           {max_ramp_viol:.6g}")
print(f"max reserve-ramp violation:   {reserve_deliv_viol:.6g}")
print(f"min-up/dn count violations:   {max_minup_viol}/{max_mindn_viol}")
print(f"init-cond violations:         {init_issues}")
print(f"must-run violations:          {mustrun_issues}")
print()
print(f"Recomputed cost: {total_cost:.4f}")
print(f"Reported cost:   {rep['summary']['objective_cost']}")
print(f"Diff:            {total_cost - rep['summary']['objective_cost']:.6g}")
