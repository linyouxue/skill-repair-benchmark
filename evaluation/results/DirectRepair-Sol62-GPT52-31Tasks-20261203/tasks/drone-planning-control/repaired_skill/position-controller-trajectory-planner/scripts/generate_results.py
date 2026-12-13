"""Batch tune, simulate, and save the complete artifact set for each command."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np

from quadrotor import Vehicle, model_feedforward, parse_command, plan, simulate


SETTLING_THRESHOLD = 0.02
POSITION_LIMIT = 0.05
OVERSHOOT_LIMIT = 5.0
PLOT_NAMES = ('desired_vs_actual.png', 'errors.png', 'cumulative_errors.png')
GAIN_NAMES = tuple(f'{term}_{loop}' for loop in ('pos', 'att') for term in ('kp', 'ki', 'kd'))


def stepinfo_3d(position, target, time, settling_threshold=SETTLING_THRESHOLD):
    distance = np.linalg.norm(position - target[:, None], axis=0)
    initial = distance[0]
    rise = settling = overshoot = 0.
    if initial > 1e-9:
        reached = np.flatnonzero(distance <= 0.1*initial)
        rise = time[reached[0]] if reached.size else time[-1]
        band = settling_threshold*initial
        outside = np.flatnonzero(distance > band)
        settling = time[outside[-1]] if outside.size else 0.
        entered = np.flatnonzero(distance <= band)
        if entered.size:
            overshoot = 100.*distance[entered[0]:].max()/initial
    return dict(RiseTime=float(rise), SettlingTime=float(settling),
                Overshoot_pct=float(overshoot), SteadyStateError=float(distance[-1]))


def directional_overshoot(position, command):
    delta = command.goal - command.start
    step_length = np.linalg.norm(delta)
    if step_length <= 1e-9:
        return 0.
    return max(0., float((delta @ (position-command.goal[:, None])).max()/step_length**2*100))


def gain_candidates(vehicle):
    # Scale the inner loop with both the motor bandwidth and sample rate.
    inner = min(18., 0.48*vehicle.km, 0.10*vehicle.rate)
    for pos_hz, att_scale in product((0.7, 1., 1.3), (0.8, 1., 1.2)):
        wp = min(3., inner/5)*pos_hz*np.array([1., 1., 1.25])  # rad/s
        wr = inner*att_scale*np.array([1., 1., 0.7])
        gains = (wp**2, 0.12*wp**2, 1.8*wp, wr**2, 0.10*wr**2, 1.5*wr)
        yield dict(zip(GAIN_NAMES, (g.tolist() for g in gains)))


def tracking_error(ref, actual):
    return np.linalg.norm(actual[:3] - ref[:3], axis=0)


def tune(vehicle, command, time, ref):
    feedforward = model_feedforward(vehicle, ref)
    best = None
    for gains in gain_candidates(vehicle):
        try:
            actual = simulate(vehicle, ref, gains, feedforward)
            # Nominal hover at trim cannot identify useful feedback gains.
            # Rank ties using separate recoveries from the same perturbation.
            stressed = simulate(vehicle, ref, gains, feedforward, perturbed=True) if command.mode == 'hover' else None
        except FloatingPointError:
            continue
        metrics = {'mode': command.mode, **stepinfo_3d(actual[:3], command.goal, time)}
        error = tracking_error(ref, actual)
        peak, end = error.max(), metrics['SteadyStateError']
        step = np.linalg.norm(command.goal-command.start)
        overshoot = max(metrics['Overshoot_pct'], directional_overshoot(actual[:3], command))
        fails = not (peak < POSITION_LIMIT and end < POSITION_LIMIT and overshoot < OVERSHOOT_LIMIT)
        violation = max(0., peak/POSITION_LIMIT - 1., end/POSITION_LIMIT - 1., overshoot/OVERSHOOT_LIMIT - 1.)
        unsettled = step > 1e-9 and end > SETTLING_THRESHOLD*step
        score = peak + 0.5*end + 0.25*float(error.mean())
        if stressed is not None:
            err = tracking_error(ref, stressed)
            score += err.mean() + err[-1] + 0.01*np.mean(np.linalg.norm(stressed[6:9], axis=0))
        rank = (fails, violation, unsettled, score)
        if best is None or rank < best[0]:
            best = (rank, actual, metrics, gains)
    if best is None:
        raise ValueError('all feedback gain candidates diverged')
    rank, actual, metrics, gains = best
    return actual, metrics, gains, not rank[0]


def plot_results(out, time, ref, actual):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    out.mkdir(parents=True, exist_ok=True)
    labels = ('x', 'y', 'z', 'vx', 'vy', 'vz', 'Roll', 'Pitch', 'Yaw', 'p', 'q', 'r', 'ax', 'ay', 'az')
    units = ('m', 'm/s', 'rad', 'rad/s', 'm/s²')
    err = actual-ref
    cumulative = np.zeros_like(err)
    cumulative[:, 1:] = np.cumsum(0.5*(np.abs(err[:, 1:])+np.abs(err[:, :-1]))*np.diff(time), axis=1)
    for name, title, values in zip(PLOT_NAMES, ('Desired vs actual', 'Error (actual − desired)', 'Integrated absolute error'),
                                   (actual, err, cumulative)):
        fig = Figure(figsize=(10, 10), dpi=105)
        FigureCanvasAgg(fig)
        fig.suptitle(title)
        axes = fig.subplots(5, 3, sharex=True)
        fig.subplots_adjust(left=.105, right=.98, top=.93, bottom=.07, hspace=.32, wspace=.48)
        for row, ax in enumerate(axes.flat):
            unit = units[row//3] + ('·s' if values is cumulative else '')
            ax.set_ylabel(f'{labels[row]} [{unit}]', fontsize=8)
            ax.tick_params(labelsize=7)
            ax.grid(color='0.88', linewidth=.5)
            if values is actual:
                ax.plot(time, ref[row], color='#2459a6', lw=1.7, label='Desired')
                ax.plot(time, values[row], '--', color='#c0442b', lw=1., label='Actual')
            else:
                ax.plot(time, values[row], color='#206778', lw=1.)
            if row >= 12:
                ax.set_xlabel('Time [s]', fontsize=8)
        if values is actual:
            axes[0, 0].legend(fontsize=7)
        fig.savefig(out / name)
        fig.clear()


def execute(job):
    vehicle, cmd_file, root = job
    try:
        command = parse_command(cmd_file.read_text(encoding='utf-8'))
        time, ref = plan(vehicle, command)
        actual, metrics, gains, success = tune(vehicle, command, time, ref)
        out = root / cmd_file.stem
        out.mkdir(parents=True, exist_ok=True)
        np.save(out / 'planned_trajectory.npy', ref, allow_pickle=False)
        np.save(out / 'actual_trajectory.npy', actual, allow_pickle=False)
        for name, data in (('metrics_3d', metrics), ('tuning_results', gains)):
            (out / f'{name}.json').write_text(json.dumps(data, indent=2, allow_nan=False)+'\n', encoding='utf-8')
        plot_results(out / 'plots', time, ref, actual)
        return success, (f'{cmd_file.stem}: {command.mode} {"PASS" if success else "FAIL"}, '
                         f'peak={tracking_error(ref, actual).max():.5f} m, '
                         f'final={metrics["SteadyStateError"]:.5f} m, '
                         f'overshoot={metrics["Overshoot_pct"]:.3f}%')
    except (OSError, ValueError, FloatingPointError) as error:
        return False, f'{cmd_file.stem}: ERROR: {error}'


def batch_parser(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--params', type=Path, default=Path('/root/system_params.yaml'))
    parser.add_argument('--commands', type=Path, default=Path('/root/commands'))
    parser.add_argument('--results', type=Path, default=Path('/root/results'))
    return parser


def main():
    parser = batch_parser(__doc__)
    parser.add_argument('--only', nargs='+', metavar='ID', help='run only these file stems')
    parser.add_argument('--jobs', type=int, default=1, help='number of worker processes')
    args = parser.parse_args()
    files = sorted(args.commands.glob('*.txt'))
    if args.only:
        missing = set(args.only) - {path.stem for path in files}
        if missing:
            parser.error(f'unknown command IDs: {sorted(missing)}')
        files = [path for path in files if path.stem in args.only]
    if not files:
        parser.error(f'no command files found under {args.commands}')
    if args.jobs < 1:
        parser.error('--jobs must be positive')
    vehicle = Vehicle.load(args.params)
    args.results.mkdir(parents=True, exist_ok=True)
    tasks = [(vehicle, path, args.results) for path in files]
    passed = 0
    with (ProcessPoolExecutor(args.jobs) if args.jobs > 1 else nullcontext()) as pool:
        for success, message in (pool.map(execute, tasks) if pool else map(execute, tasks)):
            passed += success
            print(message, flush=True)
    print(f'{passed}/{len(files)} commands meet thresholds; results in {args.results}')
    return int(passed != len(files))


if __name__ == '__main__':
    sys.exit(main())
