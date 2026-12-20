"""Analytic regression cases; run with python3 -m unittest discover -s <this dir>."""

from importlib.util import find_spec
import math
import unittest

from clear_market import (
    branch_parameters, build_dc_matrices, clear_market, difference_report,
    polynomial_coefficients, target_index,
)
from build_b_matrix import calculate_line_flows


def branch(f=10, t=40, rate=50, tap=0, shift=0, status=1):
    return [f, t, 0, 0.1, 0, rate, 0, 0, tap, shift, status, -30, 30]


def fixture():
    return {
        'baseMVA': 100,
        'bus': [[10, 3, 0, 0, 0], [40, 1, 100, 0, 0]],
        'branch': [branch()],
        'gen': [[10, 0, 0, 0, 0, 1, 100, 1, 120, 0],
                [40, 0, 0, 0, 0, 1, 100, 1, 120, 0]],
        'gencost': [[2, 0, 0, 3, 0, 10, 0], [2, 0, 0, 2, 40, 0]],
        'reserve_capacity': [100, 0],
        'reserve_requirement': 20,
    }


class InputAndReportTests(unittest.TestCase):
    def test_transformer_modes_and_service_status(self):
        br = branch(tap=2, shift=10)
        self.assertEqual(branch_parameters(br), (10, 0))
        b, shift = branch_parameters(br, 'matpower')
        self.assertEqual(b, 5)
        self.assertAlmostEqual(shift, math.pi / 18)
        self.assertEqual(branch_parameters(branch(status=0, shift=10), 'matpower'), (0, 0))
        br[3] = 0
        with self.assertRaises(ValueError):
            branch_parameters(br)

    def test_signed_flow_percent_and_angle_translation(self):
        branches = [branch(tap=2, shift=10)]
        index = {10: 0, 40: 1}
        theta = [-.2, -.1]
        expected = 500 * (-.1 - math.pi / 18)
        flows = calculate_line_flows(branches, [5], theta, 100, index, 'matpower')
        shifted = calculate_line_flows(branches, [5], [a + .5 for a in theta],
                                       100, index, 'matpower')
        self.assertAlmostEqual(flows[0]['flow_MW'], expected)
        self.assertAlmostEqual(shifted[0]['flow_MW'], expected)
        self.assertAlmostEqual(flows[0]['loading_pct'], 100 * abs(expected) / 50)

    def test_target_lookup_preserves_identity(self):
        self.assertEqual(target_index([branch(status=0), branch(40, 10)], (10, 40)), 1)
        with self.assertRaises(ValueError):
            target_index([branch(), branch(40, 10)], (10, 40))
        with self.assertRaises(ValueError):
            target_index([branch(rate=0)], (10, 40))

    def test_polynomial_cost_orders(self):
        self.assertEqual(polynomial_coefficients([2, 0, 0, 1, 30, 999]), [0, 0, 30])
        self.assertEqual(polynomial_coefficients([2, 0, 0, 2, 25, 30]), [0, 25, 30])
        self.assertEqual(polynomial_coefficients([2, 0, 0, 3, .1, 25, 30]), [.1, 25, 30])
        with self.assertRaises(ValueError):
            polynomial_coefficients([2, 0, 0, 3, -.1, 25, 30])

    def test_largest_drops_aligned_by_bus(self):
        def result(cost, prices):
            return {'total_cost_dollars_per_hour': cost, 'lmp_by_bus': [
                {'bus': bus, 'lmp_dollars_per_MWh': price} for bus, price in prices]}

        base = result(100, [(90, 20), (10, 12), (30, 8), (2, 40), (77, 31)])
        cf = result(92, [(2, 39), (77, 31.2), (10, 10), (30, 8), (90, 11)])
        impact = difference_report(base, cf, 0.99)['impact_analysis']
        self.assertEqual(impact['cost_reduction_dollars_per_hour'], 8)
        self.assertEqual([x['bus'] for x in impact['buses_with_largest_lmp_drop']], [90, 10, 2])
        self.assertEqual([x['delta'] for x in impact['buses_with_largest_lmp_drop']], [-9, -2, -1])
        self.assertFalse(impact['congestion_relieved'])


@unittest.skipUnless(all(find_spec(pkg) for pkg in ('numpy', 'scipy')), 'NumPy/SciPy unavailable')
class SparseNetworkTests(unittest.TestCase):
    def test_lossless_and_reference_invariant_with_transformer(self):
        import numpy as np

        case = fixture()
        A, H, offset, _ = build_dc_matrices(
            [branch(tap=2, shift=10), branch(status=0, shift=12)], case['bus'], 'matpower')
        angle = np.array([.2, -.1])
        expected = [5 * (.3 - math.pi / 18), 0.]
        np.testing.assert_allclose((A.T @ H).toarray(), [[5, -5], [-5, 5]])
        np.testing.assert_allclose(H @ angle + offset, expected)
        np.testing.assert_allclose(H @ (angle + .43) + offset, expected)
        np.testing.assert_allclose(A.T @ expected, [expected[0], -expected[0]])


@unittest.skipUnless(all(find_spec(pkg) for pkg in ('numpy', 'scipy', 'cvxpy', 'clarabel')),
                     'Optimization dependencies unavailable')
class MarketTests(unittest.TestCase):
    def test_thermal_relaxation_and_signed_prices(self):
        case = fixture()
        report = clear_market(case, [40, 10], 20)
        base, cf = report['base_case'], report['counterfactual']
        self.assertEqual(base['total_cost_dollars_per_hour'], 2500)
        self.assertEqual(cf['total_cost_dollars_per_hour'], 2200)
        self.assertEqual(base['lmp_by_bus'], [{'bus': 10, 'lmp_dollars_per_MWh': 10},
                                             {'bus': 40, 'lmp_dollars_per_MWh': 40}])
        self.assertEqual(base['reserve_mcp_dollars_per_MWh'], 0)
        self.assertEqual(base['binding_lines'][0]['flow_MW'], 50)
        self.assertEqual(cf['binding_lines'][0]['limit_MW'], 60)
        self.assertFalse(report['impact_analysis']['congestion_relieved'])
        self.assertEqual(case['branch'][0][5], 50)

    def test_reserve_opportunity_cost_and_finite_difference(self):
        case = fixture()
        case['branch'][0][5] = 100
        case['reserve_requirement'] = 40
        base = clear_market(case, [10, 40], 20)['base_case']
        self.assertEqual(base['total_cost_dollars_per_hour'], 1600)
        self.assertEqual(base['reserve_mcp_dollars_per_MWh'], 30)
        self.assertEqual(base['lmp_by_bus'][1]['lmp_dollars_per_MWh'], 40)
        case['bus'][1][2] += 0.01
        demand_test = clear_market(case, [10, 40], 20)['base_case']
        self.assertAlmostEqual((demand_test['total_cost_dollars_per_hour'] - 1600) / .01, 40)
        case['bus'][1][2] -= 0.01
        case['reserve_requirement'] += 0.01
        reserve_test = clear_market(case, [10, 40], 20)['base_case']
        self.assertAlmostEqual((reserve_test['total_cost_dollars_per_hour'] - 1600) / .01, 30)

    def test_matpower_shunt_load_with_tap_and_shift(self):
        case = fixture()
        case['bus'][1][4] = 5
        case['branch'] = [branch(tap=2, shift=10)]
        report = clear_market(case, [10, 40], 20, model='matpower')
        self.assertEqual(report['base_case']['total_cost_dollars_per_hour'], 2700)
        self.assertEqual(report['counterfactual']['total_cost_dollars_per_hour'], 2400)

    def test_quadratic_cost(self):
        case = fixture()
        case['gencost'][0][4] = .1
        report = clear_market(case, [10, 40], 20)
        self.assertAlmostEqual(report['base_case']['total_cost_dollars_per_hour'], 2750, places=4)
        self.assertAlmostEqual(report['counterfactual']['total_cost_dollars_per_hour'], 2560, places=4)


if __name__ == '__main__':
    unittest.main()
