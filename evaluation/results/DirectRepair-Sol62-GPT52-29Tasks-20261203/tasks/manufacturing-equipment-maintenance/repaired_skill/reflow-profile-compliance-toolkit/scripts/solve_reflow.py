#!/usr/bin/env python3
"""Compute and verify the five JSON deliverables for the Cox handbook and MES schema."""

import argparse
from collections import defaultdict
import csv
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile

from extract_handbook import extract


def handbook_rules(pages):
    """Read numbers from the applicable passages, not from unrelated product examples."""
    def passage(marker):
        matches = [(i, ' '.join(p.split())) for i, p in enumerate(pages, 1)
                   if marker.casefold() in ' '.join(p.split()).casefold()]
        if len(matches) != 1:
            raise ValueError(f"Cannot identify the handbook passage {marker!r} uniquely")
        return matches[0]

    def numbers(pattern, text, topic):
        match = re.search(pattern, text, re.I)
        if not match:
            raise ValueError(f"Cannot verify the handbook rule for {topic}; review the PDF/OCR")
        return tuple(Decimal(x) for x in match.groups())

    profile_pg, profile = passage('TYPICAL PROFILE')
    _, speed = passage('SIZE THE OVEN PROPERLY')
    if not all(re.search(pattern, speed, re.I) for pattern in (
        r'BOARDS PER MINUTE\s*[x×]\s*LENGTH PER BOARD', 'LOAD FACTOR',
        'OVEN CHAMBER HEATED LENGTH', 'PROCESS DWELL TIME',
        r'speed\s+greater than the calculated',
    )):
        raise ValueError('Cannot verify the Cox conveyor speed rules')
    ramp_min, ramp_max = numbers(
        r'generally between\s+(\d+)\s*[°”"º]?\s*C\s+to\s+(\d+)\s*[°”"º]?\s*C', profile, 'preheat band')
    (ramp_limit,) = numbers(
        r'less than\s+(\d+(?:\.\d+)?)\s*[°”"º]?\s*C\s*/\s*second', profile, 'ramp limit')
    tal_min, tal_max = numbers(
        r'time is normally\s+(\d+)\s+to\s+(\d+)\s+seconds', profile, 'wetting time')
    (peak_margin,) = numbers(
        r'ceeded by approximately\s+(\d+)\s*[°”"º]?\s*C', profile, 'peak margin')
    if not (ramp_min < ramp_max and ramp_limit > 0 and 0 < tal_min <= tal_max and peak_margin > 0):
        raise ValueError('Inconsistent handbook limits')
    print(f'PDF p. {profile_pg}: preheat {ramp_min}–{ramp_max} °C, <{ramp_limit} °C/s; '
          f'TAL {tal_min}–{tal_max} s; peak screening margin {peak_margin} °C above liquidus.')
    return ramp_min, ramp_max, ramp_limit, tal_min, tal_max, peak_margin


def num(value):
    if value is None:
        return None
    try:
        x = Decimal(value.strip())
    except InvalidOperation:
        return None
    return x if x.is_finite() else None


def r2(x):
    return None if x is None else float(round(x, 2))


def csv_rows(path, required_columns):
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        missing = set(required_columns).difference(reader.fieldnames or [])
        if missing:
            raise ValueError(f'{path.name}: missing columns {sorted(missing)}')
        yield from reader


def load_inputs(data):
    runs = {}
    for row in csv_rows(data / 'mes_log.csv', (
        'run_id', 'machine_id', 'board_id', 'board_family', 'solder_liquidus_c',
        'conveyor_speed_cm_min', 'boards_per_min', 'board_length_cm', 'loading_factor', 'downtime_s',
    )):
        rid = row['run_id']
        if not rid or rid in runs or not row['board_family']:
            raise ValueError(f'Invalid/duplicate MES ID or missing family: {rid!r}')
        runs[rid] = row
    if not runs:
        raise ValueError('MES log is empty')
    traces = defaultdict(lambda: defaultdict(dict))
    for row in csv_rows(data / 'thermocouples.csv', (
        'run_id', 'machine_id', 'board_id', 'tc_id', 'time_s', 'temp_c',
    )):
        rid, tc = row['run_id'], row['tc_id']
        if rid not in runs or any(row[k] != runs[rid][k] for k in ('machine_id', 'board_id')) or not tc:
            raise ValueError(f'TC identity does not match MES: {rid!r}, {tc!r}')
        time, temp = num(row['time_s']), num(row['temp_c'])
        if time is None or temp is None:
            continue
        samples = traces[rid][tc]
        if time in samples and samples[time] != temp:
            raise ValueError(f'Conflicting duplicate TC samples: {rid}/{tc}/{time}')
        samples[time] = temp
    lots = defaultdict(dict)
    for row in csv_rows(data / 'test_defects.csv', (
        'run_id', 'lot_id', 'inspection_stage', 'defect_type', 'units_tested', 'units_pass', 'fp_yield_pct',
    )):
        if (row['inspection_stage'], row['defect_type']) != ('SUMMARY', 'yield_summary'):
            continue
        rid, lot = row['run_id'], row['lot_id']
        if rid not in runs or lot in lots[rid]:
            raise ValueError(f'Unmatched or duplicate run/lot summary: {rid}/{lot}')
        lots[rid][lot] = row
    return runs, traces, lots


def trace_metrics(samples, liquidus, preheat_min, preheat_max):
    """Max preheat slope, interpolated TAL, and sampled peak for one TC."""
    if not samples:
        return None, None, None
    max_slope = None
    peak = max(samples.values())
    tal = None
    preheating = True
    ordered = sorted(samples.items())
    for (t0, y0), (t1, y1) in zip(ordered, ordered[1:]):
        dt = t1 - t0
        if dt <= 0:
            continue
        # Temperatures can re-enter the band during cooldown; that is not preheat.
        preheating = preheating and y0 <= preheat_max and y1 <= preheat_max
        if preheating and y0 >= preheat_min and y1 >= preheat_min:
            slope = (y1 - y0) / dt
            max_slope = slope if max_slope is None else max(slope, max_slope)
        if liquidus is not None:
            if tal is None:
                tal = Decimal(0)
            if min(y0, y1) > liquidus:
                tal += dt
            elif min(y0, y1) <= liquidus < max(y0, y1):
                tal += dt * (max(y0, y1) - liquidus) / abs(y1 - y0)
    return max_slope, tal, peak


def select(metrics, index, largest=False):
    valid = [(tc, values[index]) for tc, values in metrics.items() if values[index] is not None]
    return min(valid, key=lambda item: (-item[1] if largest else item[1], item[0]), default=(None, None))


def yield_pct(lots):
    if len(lots) == 1:
        pct = num(next(iter(lots.values()))['fp_yield_pct'])
        if pct is not None and 0 <= pct <= 100:
            return pct
    tested = passed = Decimal(0)
    for row in lots.values():
        n, p = num(row['units_tested']), num(row['units_pass'])
        if n is None or p is None or n <= 0 or not 0 <= p <= n:
            return None
        tested += n
        passed += p
    return 100 * passed / tested if tested else None


def output_objects(rules, runs, traces, lots):
    lo, hi, ramp_limit, tal_min, tal_max, peak_margin = rules
    q1 = dict(ramp_rate_limit_c_per_s=r2(ramp_limit), violating_runs=[], max_ramp_by_run={})
    q3 = dict(failing_runs=[], min_peak_by_run={})
    q2, q4, q5 = [], [], []
    families = defaultdict(list)
    tal_other_hot = []
    for rid in sorted(runs):
        row = runs[rid]
        liquidus = num(row['solder_liquidus_c'])
        metrics = {tc: trace_metrics(samples, liquidus, lo, hi)
                   for tc, samples in traces.get(rid, {}).items()}
        tc, ramp = select(metrics, 0, largest=True)
        if ramp is not None and ramp >= ramp_limit:
            q1['violating_runs'].append(rid)
        q1['max_ramp_by_run'][rid] = dict(tc_id=tc, max_preheat_ramp_c_per_s=r2(ramp))

        tc, tal = select(metrics, 1)
        compliant = tal is not None and tal_min <= tal <= tal_max
        if compliant and any(v[1] is not None and v[1] > tal_max for v in metrics.values()):
            tal_other_hot.append(rid)
        q2.append(dict(run_id=rid, tc_id=tc, tal_s=r2(tal), required_min_tal_s=r2(tal_min),
                       required_max_tal_s=r2(tal_max), status='compliant' if compliant else 'non-compliant'))

        tc, peak = select(metrics, 2)
        required_peak = liquidus + peak_margin if liquidus is not None else None
        if peak is None or required_peak is None or peak < required_peak:
            q3['failing_runs'].append(rid)
        q3['min_peak_by_run'][rid] = dict(tc_id=tc, peak_temp_c=r2(peak), required_min_peak_c=r2(required_peak))

        speed, bpm, length, lf = (num(row[k]) for k in (
            'conveyor_speed_cm_min', 'boards_per_min', 'board_length_cm', 'loading_factor',
        ))
        required_speed = bpm * length / lf if (
            bpm is not None and bpm >= 0 and length is not None and length > 0 and lf is not None and 0 < lf <= 1
        ) else None
        # Q4 is the line-feed lower-bound check. No model-specific thermal ceiling is documented.
        q4.append(dict(run_id=rid, required_min_speed_cm_min=r2(required_speed),
                       actual_speed_cm_min=r2(speed), meets=speed is not None and required_speed is not None
                       and speed > required_speed))
        quality = yield_pct(lots.get(rid, {}))
        downtime = num(row['downtime_s'])
        families[row['board_family']].append((rid, quality, bpm, downtime))

    for family, members in sorted(families.items()):
        best = min((m for m in members if m[1] is not None), default=None, key=lambda m: (
            -m[1], -m[2] if m[2] is not None else Decimal('Infinity'),
            m[3] if m[3] is not None else Decimal('Infinity'), m[0],
        ))
        best_id = best[0] if best else None
        q5.append(dict(board_family=family, best_run_id=best_id,
                       runner_up_run_ids=sorted(m[0] for m in members if m[0] != best_id)))
    if tal_other_hot:
        print('Representative TAL passes, but another TC exceeds the upper limit: ' + ', '.join(tal_other_hot))
    return q1, q2, q3, q4, q5


def verify(objects, runs):
    q1, q2, q3, q4, q5 = objects
    ids = sorted(runs)
    if not (list(q1['max_ramp_by_run']) == list(q3['min_peak_by_run']) ==
            [r['run_id'] for r in q2] == [r['run_id'] for r in q4] == ids):
        raise ValueError('Missing, duplicate or unsorted run outputs in Q01–Q04')
    for failures in (q1['violating_runs'], q3['failing_runs']):
        if failures != sorted(set(failures)) or not set(failures) <= set(ids):
            raise ValueError('Invalid run list')
    expected = defaultdict(list)
    for rid in ids:
        expected[runs[rid]['board_family']].append(rid)
    if [r['board_family'] for r in q5] != sorted(expected):
        raise ValueError('Missing, duplicate or unsorted board families')
    for row in q5:
        best, others = row['best_run_id'], row['runner_up_run_ids']
        family_ids = expected[row['board_family']]
        if (best is not None and best not in family_ids) or others != [r for r in family_ids if r != best]:
            raise ValueError(f"Invalid Q05 members for {row['board_family']}")


def write_outputs(out, objects, runs):
    verify(objects, runs)
    payloads = [json.dumps(o, indent=2, allow_nan=False) + '\n' for o in objects]
    out.mkdir(parents=True, exist_ok=True)
    for i, text in enumerate(payloads, 1):
        target = out / f'q{i:02d}.json'
        with NamedTemporaryFile('w', encoding='utf-8', dir=out, delete=False) as fh:
            fh.write(text)
            staging = Path(fh.name)
        staging.chmod(0o644)
        staging.replace(target)
    reread = tuple(json.loads((out / f'q{i:02d}.json').read_text(encoding='utf-8')) for i in range(1, 6))
    verify(reread, runs)
    if reread != objects:
        raise ValueError('JSON read-back differs from computed outputs')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=Path('/app/data'))
    parser.add_argument('--output-dir', type=Path, default=Path('/app/output'))
    parser.add_argument('--offline-pdf', action='store_true')
    args = parser.parse_args()
    try:
        pdf = args.data_dir / 'handbook.pdf'
        try:
            rules = handbook_rules(extract(pdf, args.offline_pdf))
        except ValueError:
            if args.offline_pdf:
                raise
            rules = handbook_rules(extract(pdf, offline=True))
        runs, traces, lots = load_inputs(args.data_dir)
        objects = output_objects(rules, runs, traces, lots)
        write_outputs(args.output_dir, objects, runs)
    except (OSError, ValueError) as exc:
        print(f'Reflow analysis failed: {exc}', file=sys.stderr)
        return 1
    print(f'Wrote and verified q01.json–q05.json for {len(runs)} MES runs and {len(objects[4])} board families.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
