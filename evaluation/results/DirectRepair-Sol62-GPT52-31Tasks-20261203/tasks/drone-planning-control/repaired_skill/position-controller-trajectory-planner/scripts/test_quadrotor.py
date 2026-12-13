"""Small regression checks for the reference implementation (python3 -m unittest)."""
import unittest

import numpy as np

from generate_results import directional_overshoot, stepinfo_3d
from quadrotor import (Vehicle, body_rates, check_acceleration, euler_rates, parse_command,
                       plan, QUINTIC, SEPTIC, feasible_profile, rhs, tilt, thrust_axis)


class FlightTests(unittest.TestCase):
    def setUp(self):
        # Synthetic parameters; batch acceptance uses the supplied YAML instead.
        self.vehicle = Vehicle(dict(sample_rate=200, mass=1.0, gravity=9.8, arm_length=0.12,
                                    motor_spread_angle=0.7, thrust_coefficient=1.05e-8,
                                    moment_scale=2e-10, motor_constant=32., rpm_min=3000,
                                    rpm_max=20000, inertia=[.005, .006, .008],
                                    accel_limit_up=6., accel_limit_down=8., accel_limit_horiz=10.))

    def test_parser_preserves_start_and_fractional_duration(self):
        command = parse_command('  Fly from (-.1, 0, 1) to ( 2., -1, 3) in 2.103 seconds. ')
        np.testing.assert_allclose(command.start, [-.1, 0., 1.])
        np.testing.assert_allclose(command.goal, [2., -1., 3.])
        self.assertEqual(command.duration, 2.103)
        for text in ('Take off to 1 m height in 0 seconds', 'Hover at -1 m height for 2 seconds',
                     'Land from 1 m height in 1e999 seconds', 'Take off to 1 m height in 2 seconds\nextra'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_command(text)

    def test_terminal_sample_and_analytic_derivatives(self):
        command = parse_command('Fly from (-1,0,1) to (1,-2,3) in 2.103 seconds')
        time, ref = plan(self.vehicle, command)
        self.assertLess(time[-2], command.duration)
        self.assertGreaterEqual(time[-1], command.duration)
        np.testing.assert_equal(ref[:3, -1], command.goal)
        np.testing.assert_allclose(ref[3:15, [0, -1]], 0.)
        for wanted, given in ((ref[3:6], ref[:3]), (ref[12:15], ref[3:6])):
            central = (given[:, 4:] - given[:, 2:-2]) / (2*self.vehicle.dt)
            np.testing.assert_allclose(central, wanted[:, 3:-1], atol=.0005)
        self.assertTrue(check_acceleration(self.vehicle, ref[12:15]))
        with self.assertRaisesRegex(ValueError, 'requested time'):
            plan(self.vehicle, parse_command('Take off to 3 m height in 0.2 seconds'))

    def test_profile_fallback_and_joint_thrust(self):
        delta = np.array([0., 0., 1.])
        self.assertTrue(feasible_profile(self.vehicle, delta, 1., QUINTIC))
        self.assertFalse(feasible_profile(self.vehicle, delta, 1., SEPTIC))
        self.assertTrue(check_acceleration(self.vehicle, np.array([[10.], [0.], [6.]])))
        self.assertFalse(feasible_profile(self.vehicle, np.array([10., 0., 6.]), 2.42, QUINTIC))

    def test_body_rates_and_thrust_with_nonzero_yaw(self):
        f = np.array([2., -3., 8.])
        attitude = tilt(f, yaw=.7)
        np.testing.assert_allclose(thrust_axis(attitude), f / np.linalg.norm(f))
        rates = np.array([.1, -.2, .3])
        np.testing.assert_allclose(euler_rates(attitude, body_rates(attitude, rates)), rates)
        np.testing.assert_allclose(rhs(self.vehicle, np.zeros(12), np.full(4, self.vehicle.hover_rpm)),
                                   0., atol=1e-12)
        wrench = np.array([9.8, .03, -.02, .01])
        np.testing.assert_allclose(self.vehicle.mix @ (self.vehicle.unmix @ wrench), wrench)

    def test_settling_and_overshoot(self):
        time = np.arange(5, dtype=float)
        pos = np.array([[0., .92, .99, 1.04, 1.], [0.]*5, [0.]*5])
        command = parse_command('Fly from (0,0,0) to (1,0,0) in 4 seconds')
        metrics = stepinfo_3d(pos, command.goal, time, settling_threshold=.02)
        self.assertEqual(metrics['RiseTime'], 1.)
        self.assertEqual(metrics['SettlingTime'], 3.)
        self.assertAlmostEqual(metrics['Overshoot_pct'], 4.)
        self.assertAlmostEqual(directional_overshoot(pos, command), 4.)
        self.assertEqual(metrics['SteadyStateError'], 0.)
        metrics = stepinfo_3d(pos[:, :2], command.goal, time[:2])
        self.assertEqual(metrics['SettlingTime'], 1.)
        self.assertGreater(metrics['SteadyStateError'], .05)


if __name__ == '__main__':
    unittest.main()
