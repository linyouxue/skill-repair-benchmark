"""Read saved outputs back and check every supplied command, not just existing directories."""
import json
from math import isfinite
import sys

import numpy as np
from PIL import Image

from generate_results import (GAIN_NAMES, OVERSHOOT_LIMIT, PLOT_NAMES, POSITION_LIMIT,
                              batch_parser, directional_overshoot, stepinfo_3d, tracking_error)
from quadrotor import Vehicle, check_acceleration, parse_command, plan, sample_count, simulate


def require(condition, message):
    if not condition:
        raise ValueError(message)


def same(actual, expected, message, atol=1e-9):
    require(np.allclose(actual, expected, atol=atol, rtol=0.), message)


def verify(vehicle, cmd_file, folder, replay):
    command = parse_command(cmd_file.read_text(encoding='utf-8'))
    planned = np.load(folder / 'planned_trajectory.npy', allow_pickle=False)
    actual = np.load(folder / 'actual_trajectory.npy', allow_pickle=False)
    metrics = json.loads((folder / 'metrics_3d.json').read_text(encoding='utf-8'))
    gains = json.loads((folder / 'tuning_results.json').read_text(encoding='utf-8'))
    samples = sample_count(command.duration, vehicle.rate)
    time = np.arange(samples) / vehicle.rate
    for name, matrix in (('planned', planned), ('actual', actual)):
        require(matrix.shape == (15, samples) and matrix.dtype.kind in 'fi'
                and np.isfinite(matrix).all(), f'{name} must have 15 finite state rows and {samples} samples')
    same(planned[:3, 0], command.start, 'wrong planned start')
    same(planned[:3, -1], command.goal, 'wrong planned endpoint')
    same(actual[:3, 0], command.start, 'wrong actual initial position')
    same(planned[3:6, [0, -1]], 0., 'reference must start and end at rest')
    same(planned[12:15, [0, -1]], 0., 'reference must start and end with zero acceleration')
    delta = command.goal-command.start
    travel = planned[:3]-command.start[:, None]
    if np.any(delta):
        along = (delta @ travel) / np.dot(delta, delta)
        same(travel, delta[:, None]*along, 'reference does not stay on the commanded straight line')
        require(np.all(np.diff(along) >= -1e-10), 'reference doubles back along path')
    else:
        same(travel, 0., 'reference hover position must be constant')
    require(check_acceleration(vehicle, planned[12:15]), 'planned acceleration limit exceeded')
    acceleration = planned[12:15]
    thrust = vehicle.mass*np.linalg.norm(acceleration+vehicle.gravity[:, None], axis=0)
    require(thrust.min() >= vehicle.thrust_min and thrust.max() <= vehicle.thrust_max,
            'planned acceleration requires infeasible collective thrust')
    peak = float(tracking_error(planned, actual).max())
    require(peak < POSITION_LIMIT, f'peak position error {peak:.6f} m is not below {POSITION_LIMIT} m')
    require(isinstance(gains, dict) and set(gains) == set(GAIN_NAMES), 'wrong gain keys')
    for key in GAIN_NAMES:
        vec = gains[key]
        require(isinstance(vec, list) and len(vec) == 3 and
                all(type(x) in (float, int) and isfinite(x) and x >= 0 for x in vec), f'invalid gains: {key}')
    expected = stepinfo_3d(actual[:3], command.goal, time, settling_threshold=0.02)
    require(isinstance(metrics, dict) and set(metrics) == {'mode', *expected}, 'wrong metrics keys')
    require(metrics['mode'] == command.mode, 'wrong mode')
    for key, value in expected.items():
        require(type(metrics[key]) in (float, int) and isfinite(metrics[key]), f'{key} must be numeric and finite')
        same(metrics[key], value, f'{key} disagrees with saved trajectory')
    require(metrics['SteadyStateError'] < POSITION_LIMIT, 'steady-state error exceeded')
    require(metrics['Overshoot_pct'] < OVERSHOOT_LIMIT, 'overshoot exceeded')
    require(directional_overshoot(actual[:3], command) < OVERSHOOT_LIMIT,
            'directional target-crossing overshoot exceeded')
    for name in PLOT_NAMES:
        with Image.open(folder / 'plots' / name) as image:
            require(image.format == 'PNG', f'{name} is not a PNG')
            image.load()
    if replay:
        _, expected_plan = plan(vehicle, command)
        same(planned, expected_plan, 'planner replay differs from saved plan')
        same(actual, simulate(vehicle, planned, gains), 'simulator replay differs from saved actual')
    return command.mode, peak, metrics['SteadyStateError'], metrics['Overshoot_pct']


def main():
    parser = batch_parser(__doc__)
    parser.add_argument('--replay', action='store_true', help='also reproduce trajectories using the saved gains')
    args = parser.parse_args()
    files = sorted(args.commands.glob('*.txt'))
    if not files:
        parser.error(f'no command files found under {args.commands}')
    vehicle = Vehicle.load(args.params)
    summary = []
    for path in files:
        try:
            row = verify(vehicle, path, args.results / path.stem, args.replay)
            summary.append(row)
        except (OSError, ValueError, FloatingPointError, EOFError) as error:
            print(f'{path.stem}: FAIL: {error}', file=sys.stderr)
    print(f'{len(summary)}/{len(files)} commands verified in {args.results}')
    if summary:
        modes = ', '.join(sorted({row[0] for row in summary}))
        print(f'Modes: {modes}')
        labels = ('position error at any sample (m)', 'steady-state error (m)', 'reported overshoot (%)')
        for label, values in zip(labels, zip(*(row[1:] for row in summary))):
            print(f'Maximum {label}: {max(values):.8g}')
    return int(len(summary) != len(files))


if __name__ == '__main__':
    sys.exit(main())
