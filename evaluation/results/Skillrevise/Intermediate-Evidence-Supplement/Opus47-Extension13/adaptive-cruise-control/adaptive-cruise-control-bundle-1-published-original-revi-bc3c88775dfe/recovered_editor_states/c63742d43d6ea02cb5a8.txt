"""Offline tuner for the speed and distance PID gains.

Searches small grids using a plant model identical to simulation.py, scores
per the skill rubric, and writes tuning_results.yaml.
"""

import math
import pandas as pd
import yaml

from acc_system import AdaptiveCruiseControl


def _is_present(x):
    if x is None:
        return False
    try:
        return not math.isnan(float(x))
    except (TypeError, ValueError):
        return False


def simulate(config, sensors):
    dt = float(config['simulation']['dt'])
    max_accel = float(config['vehicle']['max_acceleration'])
    min_accel = float(config['vehicle']['max_deceleration'])
    acc = AdaptiveCruiseControl(config)

    ego_speed = 0.0
    sim_distance = None
    had_lead_prev = False

    times, speeds, modes, dists, dist_errs = [], [], [], [], []
    for _, r in sensors.iterrows():
        t = float(r['time'])
        lp_raw, d_raw = r['lead_speed'], r['distance']
        lead_present = _is_present(lp_raw) and _is_present(d_raw)
        if lead_present:
            lead_speed = float(lp_raw)
            if not had_lead_prev:
                sim_distance = float(d_raw)
        else:
            lead_speed = None
            sim_distance = None

        a, m, de = acc.compute(ego_speed, lead_speed, sim_distance, dt)

        times.append(t)
        speeds.append(ego_speed)
        modes.append(m)
        dists.append(sim_distance if lead_present else None)
        dist_errs.append(de)

        a = max(min_accel, min(max_accel, a))
        ego_speed = max(0.0, ego_speed + a * dt)
        if lead_present:
            sim_distance = max(0.0, sim_distance + (lead_speed - ego_speed) * dt)
        had_lead_prev = lead_present

    return times, speeds, modes, dists, dist_errs


def score_speed(times, speeds, modes, set_speed, first_lead_t):
    end_t = first_lead_t if first_lead_t is not None else 30.0
    end_t = min(end_t, 30.0)

    t10 = t90 = None
    peak = 0.0
    tail = []
    for t, v in zip(times, speeds):
        if t > end_t:
            break
        if t10 is None and v >= 0.1 * set_speed:
            t10 = t
        if t90 is None and v >= 0.9 * set_speed:
            t90 = t
        if v > peak:
            peak = v
        if t >= end_t - 5.0:
            tail.append(v)

    if t10 is None or t90 is None:
        rise = 30.0
    else:
        rise = t90 - t10
    overshoot_pct = max(0.0, (peak - set_speed) / set_speed * 100.0)
    sse = abs(set_speed - (sum(tail) / len(tail))) if tail else 10.0

    # Weight: fast rise, little overshoot, low SSE. Heavy penalty if overshoot
    # or SSE breach the targets (5% and 0.5 m/s).
    penalty = 0.0
    if overshoot_pct > 5.0:
        penalty += (overshoot_pct - 5.0) * 10
    if sse > 0.5:
        penalty += (sse - 0.5) * 20
    return rise + 2.0 * overshoot_pct + 10.0 * sse + penalty


def score_distance(times, modes, dists, dist_errs, set_speed, lead_speeds):
    # quasi-steady follow window: lead_speed < set_speed and >=5s since last mode change
    last_change = times[0]
    prev_mode = modes[0]
    follow_errs = []
    min_dist = float('inf')
    for i, (t, m, d, de) in enumerate(zip(times, modes, dists, dist_errs)):
        if m != prev_mode:
            last_change = t
            prev_mode = m
        if m in ('follow', 'emergency') and d is not None:
            if d < min_dist:
                min_dist = d
        if m == 'follow' and lead_speeds[i] is not None and lead_speeds[i] < set_speed:
            if t - last_change >= 5.0 and de is not None:
                follow_errs.append(de)

    if not follow_errs:
        sse = 50.0
    else:
        sse = sum(e * e for e in follow_errs) / len(follow_errs)

    penalty = 0.0
    if min_dist <= 5.0:
        penalty += 10000.0
    return sse + penalty


def main():
    with open('vehicle_params.yaml') as f:
        base_config = yaml.safe_load(f)
    sensors = pd.read_csv('sensor_data.csv')

    lead_mask = sensors['lead_speed'].notna() & sensors['distance'].notna()
    first_lead_t = float(sensors.loc[lead_mask.idxmax(), 'time']) if lead_mask.any() else None
    lead_speeds = [float(v) if _is_present(v) else None for v in sensors['lead_speed']]
    set_speed = float(base_config['acc_settings']['set_speed'])

    # ---- Stage 1: tune speed PID with a reasonable distance PID placeholder ----
    placeholder_dist = {'kp': 0.5, 'ki': 0.0, 'kd': 0.0}
    best_speed = None
    best_speed_score = float('inf')
    for kp in [0.3, 0.5, 0.8, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0]:
        for ki in [0.0, 0.05, 0.1, 0.2, 0.4, 0.8]:
            for kd in [0.0, 0.1, 0.3, 0.5, 1.0]:
                cfg = {**base_config,
                       'pid_speed': {'kp': kp, 'ki': ki, 'kd': kd},
                       'pid_distance': placeholder_dist}
                times, speeds, modes, _, _ = simulate(cfg, sensors)
                s = score_speed(times, speeds, modes, set_speed, first_lead_t)
                if s < best_speed_score:
                    best_speed_score = s
                    best_speed = {'kp': kp, 'ki': ki, 'kd': kd}
    print('best speed gains:', best_speed, 'score:', best_speed_score)

    # ---- Stage 2: tune distance PID with the chosen speed PID ----
    best_dist = None
    best_dist_score = float('inf')
    for kp in [0.3, 0.5, 0.7, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0]:
        for ki in [0.0, 0.01, 0.05, 0.1, 0.2, 0.4]:
            for kd in [0.0, 0.1, 0.2, 0.3, 0.5, 1.0]:
                cfg = {**base_config,
                       'pid_speed': best_speed,
                       'pid_distance': {'kp': kp, 'ki': ki, 'kd': kd}}
                times, speeds, modes, dists, dist_errs = simulate(cfg, sensors)
                s = score_distance(times, modes, dists, dist_errs,
                                   set_speed, lead_speeds)
                if s < best_dist_score:
                    best_dist_score = s
                    best_dist = {'kp': kp, 'ki': ki, 'kd': kd}
    print('best distance gains:', best_dist, 'score:', best_dist_score)

    out = {'pid_speed': best_speed, 'pid_distance': best_dist}
    with open('tuning_results.yaml', 'w') as f:
        yaml.dump(out, f, default_flow_style=False, sort_keys=False)
    print('Wrote tuning_results.yaml')


if __name__ == '__main__':
    main()
