#!/usr/bin/env python3
"""Reference check for largest inactivity session per completed key in bounded CSVs."""

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import re
import sys


def columns(value):
    try:
        indices = tuple(map(int, value.split(',')))
        if len(indices) == 3 and min(indices) >= 0:
            return indices
    except ValueError:
        pass
    raise argparse.ArgumentTypeError('expected three zero-based indices: TIME,KEY,CODE')


def read_events(path, indices, label):
    """Yield (time, key, code); fail with file and line rather than dropping rows."""
    opener = gzip.open if path.endswith('.gz') else open
    codes = Counter()
    regressions = 0
    previous = None
    with opener(path, 'rt', encoding='utf-8', newline='') as handle:
        reader = csv.reader(handle, strict=True)
        try:
            for row in reader:
                if not row:
                    continue
                ts, key, code = (int(row[index]) for index in indices)
                regressions += previous is not None and ts < previous
                previous = ts
                codes[code] += 1
                yield ts, key, code
        except (csv.Error, IndexError, ValueError) as exc:
            raise ValueError(f'{path}:{reader.line_num}: invalid event row: {exc}') from exc
    print(f'{label}: code counts={dict(sorted(codes.items()))}; '
          f'timestamp regressions={regressions}', file=sys.stderr)


def largest_stage(times, gap):
    """Times must be sorted; equality starts a new session, not a merge."""
    previous = None
    size = largest = stages = 0
    for ts in times:
        if previous is None or ts - previous >= gap:
            size = 0
            stages += 1
        size += 1
        largest = max(size, largest)
        previous = ts
    return largest, stages


def reference(args):
    ends = {}
    completion_rows = 0
    for ts, key, code in read_events(args.completion_input, args.completion_columns, 'completion input'):
        if code in args.completion_code:
            ends[key] = min(ts, ends.get(key, ts))
            completion_rows += 1

    times = defaultdict(list)
    after = before_or_at = uncovered = 0
    for ts, key, code in read_events(args.activity_input, args.activity_columns, 'activity input'):
        if code not in args.activity_code:
            continue
        end = ends.get(key)
        if end is None:
            uncovered += 1
        elif ts > end:
            after += 1
        else:
            times[key].append(ts)
            before_or_at += 1

    expected = {}
    stage_histogram = Counter()
    for key in ends:
        largest, stages = largest_stage(sorted(times.get(key, ())), args.gap)
        stage_histogram[stages] += 1
        if largest or args.empty_keys == 'zero':
            expected[key] = largest
    print(f'selected completion rows={completion_rows}; completed keys={len(ends)}; '
          f'activity rows at/before completion={before_or_at}; after completion={after}; '
          f'without completion={uncovered}', file=sys.stderr)
    print(f'completed keys by number of stages={dict(sorted(stage_histogram.items()))}; '
          f'expected tuples={len(expected)}', file=sys.stderr)
    return expected


def compare(path, expected):
    actual = {}
    duplicates = set()
    with open(path, encoding='utf-8') as handle:
        for line_no, line in enumerate(handle, 1):
            match = re.fullmatch(r'\((-?[0-9]+),([0-9]+)\)', line.rstrip('\n'))
            if not match:
                raise ValueError(f'{path}:{line_no}: expected (integer,nonnegative_integer)')
            key, value = map(int, match.groups())
            if key in actual:
                duplicates.add(key)
            else:
                actual[key] = value
    differences = {
        'missing keys': sorted(expected.keys() - actual.keys()),
        'unexpected keys (key, actual)': [(key, actual[key]) for key in sorted(actual.keys() - expected.keys())],
        'duplicate keys': sorted(duplicates),
        'wrong counts (key, expected, actual)': [
            (key, expected[key], actual[key]) for key in sorted(expected.keys() & actual.keys())
            if expected[key] != actual[key]
        ],
    }
    for label, items in differences.items():
        print(f'{label}: {len(items)}' + (f'; examples={items[:8]}' if items else ''), file=sys.stderr)
    if any(differences.values()):
        return 1
    print(f'Match: {len(actual)} tuples', file=sys.stderr)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        'Contract: headerless inputs, earliest selected completion per key, activity at the '
        'completion timestamp included, split at gap equality, count every activity row. '
        'For other contracts, adapt the oracle before using it.'))
    for kind in ('activity', 'completion'):
        parser.add_argument(f'--{kind}-input', required=True, help='one CSV or .gz CSV')
        parser.add_argument(f'--{kind}-columns', required=True, type=columns, metavar='TIME,KEY,CODE',
                            help='zero-based CSV column indices in this order')
        parser.add_argument(f'--{kind}-code', required=True, type=int, action='append',
                            help='select event code (repeat to select multiple codes)')
    parser.add_argument('--gap', required=True, type=int, help='positive threshold in raw timestamp units')
    parser.add_argument('--empty-keys', required=True, choices=('omit', 'zero'),
                        help='completed keys with no eligible activity')
    parser.add_argument('--actual', help='check this tuple file instead of printing reference tuples')
    args = parser.parse_args()
    if args.gap <= 0:
        parser.error('--gap must be positive')
    try:
        expected = reference(args)
        if args.actual is not None:
            return compare(args.actual, expected)
        for key, count in sorted(expected.items()):
            print(f'({key},{count})')
        return 0
    except (ValueError, OSError, EOFError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
