"""Hand-expected regression tests for the bounded session oracle (stdlib-only)."""

import gzip
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CHECKER = Path(__file__).with_name('check_keyed_sessions.py')
JOB = 5_000_000_001


class SessionCheckerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        # Use small raw timestamp units; the algorithm must not assume milliseconds.
        activities = [
            (87, JOB, 2, 0),  # after completion, read before all earlier rows
            (19, JOB, 7, 0),
            (10, JOB, 7, 0),
            (11, JOB, 7, 3),  # same task failed and was resubmitted
            (19, JOB, 8, 0),  # concurrent submit
            (24, JOB, 2, 1),  # must not bridge the exact idle gap
            (29, JOB, 2, 0),
            (30, JOB, 3, 0),
            (5, 2, 0, 0), (6, 2, 0, 0),  # inclusive finish tie changes count
            (4, 3, 0, 0),  # cancelled
            (4, 4, 0, 0),  # never completed
        ]
        completions = [(30, JOB, 4), (100, JOB, 4), (6, 2, 4), (7, 3, 5), (8, 5, 4)]
        with gzip.open(self.root / 'activity.csv.gz', 'wt', encoding='utf-8') as f:
            for ts, key, index, code in activities:
                f.write(f'{ts},,{key},{index},,{code}\n')
        with gzip.open(self.root / 'completion.csv.gz', 'wt', encoding='utf-8') as f:
            for ts, key, code in completions:
                f.write(f'{ts},,{key},{code}\n')

    def run_checker(self, empty, *args):
        return subprocess.run([
            sys.executable, str(CHECKER), '--activity-input', str(self.root / 'activity.csv.gz'),
            '--activity-columns', '0,2,5', '--activity-code', '0',
            '--completion-input', str(self.root / 'completion.csv.gz'),
            '--completion-columns', '0,2,3', '--completion-code', '4',
            '--gap', '10', '--empty-keys', empty, *args,
        ], capture_output=True, text=True, check=False)

    def test_selected_events_sorted_and_clipped(self):
        result = self.run_checker('omit')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, f'(2,2)\n({JOB},3)\n')
        self.assertIn('after completion=1', result.stderr)

    def test_zero_policy_and_unordered_actual(self):
        actual = self.root / 'actual.txt'
        actual.write_text(f'(5,0)\n({JOB},3)\n(2,2)\n')
        result = self.run_checker('zero', '--actual', str(actual))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_reports_key_set_counts_and_duplicates_separately(self):
        actual = self.root / 'actual.txt'
        actual.write_text(f'(2,1)\n(2,1)\n(3,1)\n({JOB},3)\n')
        result = self.run_checker('zero', '--actual', str(actual))
        self.assertEqual(result.returncode, 1, result.stderr)
        for message in ('missing keys: 1', 'unexpected keys (key, actual): 1',
                        'duplicate keys: 1', 'wrong counts (key, expected, actual): 1'):
            self.assertIn(message, result.stderr)

    def test_rejects_invalid_tuple(self):
        actual = self.root / 'actual.txt'
        actual.write_text('(2, 2)\n')
        result = self.run_checker('omit', '--actual', str(actual))
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('actual.txt:1: expected (integer,nonnegative_integer)', result.stderr)


if __name__ == '__main__':
    unittest.main()
