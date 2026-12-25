"""Run the ACC simulation against sensor_data.csv using tuned gains.

Loads PID gains from tuning_results.yaml. Does not perform any tuning here.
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


def load_config(params_path='vehicle_params.yaml', gains_path='tuning_results.yaml'):
    with open(params_path, 'r') as f:
        config = yaml.safe_load(f)
    with open(gains_path, 'r') as f:
        gains = yaml.safe_load(f)
    config['pid_speed'] = gains['pid_speed']
    config['pid_distance'] = gains['pid_distance']
    return config


def _fmt(x, decimals=3):
    """Format float with up to `decimals` places, keeping one decimal minimum."""
    s = f'{x:.{decimals}f}'
    if '.' in s:
        s = s.rstrip('0').rstrip('.')
    if '.' not in s:
        s += '.0'
    return s


def run_simulation(params_path='vehicle_params.yaml',
                   gains_path='tuning_results.yaml',
                   sensor_path='sensor_data.csv',
                   output_path='simulation_results.csv'):
    config = load_config(params_path, gains_path)
    dt = float(config['simulation']['dt'])
    max_accel = float(config['vehicle']['max_acceleration'])
    min_accel = float(config['vehicle']['max_deceleration'])

    acc = AdaptiveCruiseControl(config)
    sensors = pd.read_csv(sensor_path)

    ego_speed = 0.0
    sim_distance = None  # integrated distance to lead (only valid when lead present)
    had_lead_prev = False

    rows = []
    for _, r in sensors.iterrows():
        t = float(r['time'])
        lead_speed_raw = r['lead_speed']
        dist_raw = r['distance']
        lead_present = _is_present(lead_speed_raw) and _is_present(dist_raw)

        if lead_present:
            lead_speed = float(lead_speed_raw)
            csv_distance = float(dist_raw)
            if not had_lead_prev:
                sim_distance = csv_distance  # seed on lead appearance
            # else: keep integrating sim_distance from relative velocity
        else:
            lead_speed = None
            sim_distance = None

        accel_cmd, mode, dist_err = acc.compute(
            ego_speed, lead_speed, sim_distance, dt)

        if lead_present:
            rel_speed = ego_speed - lead_speed
            ttc_val = sim_distance / rel_speed if rel_speed > 1e-6 else None
        else:
            ttc_val = None

        if mode == 'cruise':
            row_dist_err = ''
            row_dist = ''
            row_ttc = ''
        else:
            row_dist_err = _fmt(dist_err) if dist_err is not None else ''
            row_dist = _fmt(sim_distance) if sim_distance is not None else ''
            row_ttc = _fmt(ttc_val) if (ttc_val is not None and ttc_val < 1e6) else ''

        rows.append({
            'time': f'{t:.1f}',
            'ego_speed': _fmt(ego_speed, 1),
            'acceleration_cmd': _fmt(accel_cmd, 1),
            'mode': mode,
            'distance_error': row_dist_err,
            'distance': row_dist,
            'ttc': row_ttc,
        })

        # Plant update
        if accel_cmd > max_accel:
            accel_cmd = max_accel
        if accel_cmd < min_accel:
            accel_cmd = min_accel
        ego_speed = max(0.0, ego_speed + accel_cmd * dt)
        if lead_present:
            sim_distance = sim_distance + (lead_speed - ego_speed) * dt
            if sim_distance < 0.0:
                sim_distance = 0.0
        had_lead_prev = lead_present

    out = pd.DataFrame(rows, columns=['time', 'ego_speed', 'acceleration_cmd',
                                      'mode', 'distance_error', 'distance', 'ttc'])
    out.to_csv(output_path, index=False)
    return out


if __name__ == '__main__':
    run_simulation()
    print('Wrote simulation_results.csv')
