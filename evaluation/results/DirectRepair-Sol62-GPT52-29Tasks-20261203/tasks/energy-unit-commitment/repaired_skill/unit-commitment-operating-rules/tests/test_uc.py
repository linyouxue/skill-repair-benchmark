"""Tiny known-answer cases: python -m unittest discover -s <skill>/tests."""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from solve_uc import build_report, formulate
from validate_uc import validate


def unit(**overrides):
    g = dict(must_run=0, unit_on_t0=0, power_output_t0=0, time_up_t0=0,
             time_down_t0=2, time_up_minimum=1, time_down_minimum=1,
             power_output_minimum=100, power_output_maximum=160, ramp_up_limit=20,
             ramp_down_limit=20, ramp_startup_limit=110, ramp_shutdown_limit=110,
             piecewise_production=[dict(mw=x, cost=y) for x, y in [(100, 50), (120, 70), (160, 150)]],
             startup=[dict(lag=4, cost=10), dict(lag=6, cost=40)])
    g.update(overrides)
    return g


def make_case(load, reserve=None, **generators):
    return dict(time_periods=len(load), demand=load, reserves=reserve or [0]*len(load),
                thermal_generators=generators, renewable_generators={})


def solve(case):
    model, indexes = formulate(case)
    result = model.solve(seconds=10, gap=0, quiet=True)
    return result, indexes


class UnitCommitmentTest(unittest.TestCase):
    def report(self, case):
        result, indexes = solve(case)
        self.assertEqual(result.status, 0, result.message)
        report = build_report(case, result, indexes)
        validate(case, report)
        return report

    def test_legal_start_and_stop_above_normal_ramp(self):
        case = make_case([100, 118, 100, 0], [10, 2, 10, 0], g=unit(time_up_minimum=3))
        report = self.report(case)
        g, = report['thermal_generators']
        self.assertEqual(g['startup'], [1, 0, 0, 0])
        self.assertEqual(g['shutdown'], [0, 0, 0, 1])
        self.assertEqual(g['production_MW'], [100, 118, 100, 0])
        self.assertAlmostEqual(report['summary']['objective_cost'], 178)
        for idx, reason in [(0, 'startup capability'), (1, 'normal ramp'), (2, 'shutdown capability')]:
            bad = copy.deepcopy(report)
            bad['thermal_generators'][0]['reserve_MW'][idx] += 1
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                validate(case, bad)

    def test_legal_transitions_are_needed_for_low_cost(self):
        expensive = [dict(mw=x, cost=y) for x, y in [(100, 200), (120, 250), (160, 390)]]
        case = make_case([100, 100], cheap=unit(), expensive=unit(
            unit_on_t0=1, power_output_t0=100, time_up_t0=3, time_down_t0=0, piecewise_production=expensive))
        report = self.report(case)
        self.assertAlmostEqual(report['summary']['objective_cost'], 110)
        cheap, pricey = report['thermal_generators']
        self.assertEqual(cheap['startup'], [1, 0])
        self.assertEqual(pricey['shutdown'], [1, 0])

    def test_initial_mw_affects_first_hour(self):
        g = unit(unit_on_t0=1, power_output_t0=130, time_up_t0=3, time_down_t0=0)
        report = self.report(make_case([146], [4], g=g))
        self.assertAlmostEqual(report['summary']['objective_cost'], 122)
        result, _ = solve(make_case([0], g=g))
        self.assertEqual(result.status, 2, 'Initial MW above SD must forbid immediate shutdown')

    def test_standalone_reserve_cap_is_distinct_from_combined_ramp(self):
        case = make_case([125], [35], g=unit(unit_on_t0=1, power_output_t0=150,
            time_up_t0=3, ramp_down_limit=40))
        report = self.report(case)
        with self.assertRaisesRegex(ValueError, 'standalone reserve cap'):
            validate(case, report, reserve_ramp_cap=True)
        model, _ = formulate(case, reserve_ramp_cap=True)
        self.assertEqual(model.solve(seconds=10, gap=0, quiet=True).status, 2)

    def test_initial_and_in_horizon_minimum_times(self):
        for load, g in [([100], unit(time_down_t0=1, time_down_minimum=2)),
                        ([0], unit(unit_on_t0=1, power_output_t0=100, time_up_t0=1, time_up_minimum=2)),
                        ([100, 0], unit(time_up_minimum=2)),
                        ([100, 0, 100], unit(time_down_minimum=2))]:
            with self.subTest(load=load, unit=g):
                result, _ = solve(make_case(load, g=g))
                self.assertEqual(result.status, 2)

    def test_startup_lag_boundaries_and_repeated_cycles(self):
        load = [100, 0, 0, 100, 0, 100, 0, 0, 0, 100]
        tiers = [dict(lag=i, cost=i*10) for i in (1, 2, 3, 6)]
        report = self.report(make_case(load, g=unit(time_down_t0=6, startup=tiers)))
        self.assertEqual(report['summary']['total_startups'], 4)
        self.assertAlmostEqual(report['summary']['objective_cost'], 200 + 60 + 20 + 10 + 30)

    def test_renewables_respect_both_bounds_under_must_run(self):
        case = make_case([150, 130], [0, 5], g=unit(must_run=1))
        case['renewable_generators'] = {
            'fixed': dict(power_output_minimum=[20, 20], power_output_maximum=[20, 20]),
            'flex': dict(power_output_minimum=[15, 5], power_output_maximum=[20, 100]),
        }
        report = self.report(case)
        self.assertEqual(report['renewable_generators'][1]['production_MW'], [20, 10])
        self.assertEqual(report['thermal_generators'][0]['production_MW'], [110, 100])
        self.assertAlmostEqual(report['summary']['objective_cost'], 120)


if __name__ == '__main__':
    unittest.main()
