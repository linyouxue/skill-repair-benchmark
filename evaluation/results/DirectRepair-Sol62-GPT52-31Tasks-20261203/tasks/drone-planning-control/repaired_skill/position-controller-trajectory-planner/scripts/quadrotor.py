"""Command parsing, reference generation, and a sampled quadrotor simulator."""
from dataclasses import dataclass
from math import ceil, cos, exp, expm1, hypot, isfinite, sin, sqrt
from pathlib import Path
import re

import numpy as np
from numpy.polynomial import Polynomial
import yaml


@dataclass(frozen=True)
class Command:
    mode: str
    start: np.ndarray
    goal: np.ndarray
    duration: float


NUMBER = r'([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?)'
POINT = r'\(\s*' + r'\s*,\s*'.join([NUMBER] * 3) + r'\s*\)'
TIME = rf'{NUMBER}\s+seconds?\.?'
PATTERNS = {
    'takeoff': rf'take\s+off\s+to\s+{NUMBER}\s*m\s+height\s+in\s+{TIME}',
    'hover': rf'hover\s+at\s+{NUMBER}\s*m\s+height\s+for\s+{TIME}',
    'land': rf'land\s+from\s+{NUMBER}\s*m\s+height\s+in\s+{TIME}',
    'fly': rf'fly\s+from\s*{POINT}\s+to\s*{POINT}\s+in\s+{TIME}',
}


def parse_command(text):
    """One command per file; each starts from its own specified steady state."""
    for mode, pattern in PATTERNS.items():
        match = re.fullmatch(pattern, text.strip(), re.IGNORECASE)
        if not match:
            continue
        *values, duration = map(float, match.groups())
        if not all(map(isfinite, (*values, duration))) or duration <= 0:
            raise ValueError('positions must be finite and duration must be positive and finite')
        if mode == 'fly':
            start, goal = np.array(values[:3]), np.array(values[3:])
        else:
            at_height = np.array([0., 0., values[0]])
            start = np.zeros(3) if mode == 'takeoff' else at_height.copy()
            goal = np.zeros(3) if mode == 'land' else at_height
        if min(start[2], goal[2]) < 0:
            raise ValueError('altitudes must be nonnegative')
        return Command(mode, start, goal, duration)
    raise ValueError(f'unsupported command: {text.strip()!r}')


class Vehicle:
    def __init__(self, params):
        def positive(key):
            val = float(params[key])
            if not isfinite(val) or val <= 0:
                raise ValueError(f'{key} must be positive and finite')
            return val

        self.rate = positive('sample_rate')
        self.dt = 1 / self.rate
        self.mass = positive('mass')
        self.g = positive('gravity')
        self.gravity = np.array([0., 0., self.g])
        self.km = positive('motor_constant')
        self.rpm_min = positive('rpm_min')
        self.rpm_max = positive('rpm_max')
        self.up = positive('accel_limit_up')
        self.down = positive('accel_limit_down')
        self.horiz = positive('accel_limit_horiz')
        self.inertia = np.asarray(params['inertia'], dtype=float)
        if self.inertia.shape != (3,) or not np.isfinite(self.inertia).all() or min(self.inertia) <= 0:
            raise ValueError('expected three positive diagonal inertias')
        c_t = positive('thrust_coefficient')
        c_q = positive('moment_scale')
        arm = positive('arm_length')
        angle = float(params['motor_spread_angle'])
        x, y = arm * cos(angle), arm * sin(angle)
        self.mix = np.array([[c_t] * 4, [y*c_t, y*c_t, -y*c_t, -y*c_t],
                             [-x*c_t, x*c_t, x*c_t, -x*c_t], [-c_q, c_q, -c_q, c_q]])
        self.unmix = np.linalg.inv(self.mix)
        self.hover_rpm = sqrt(self.mass * self.g / (4 * c_t))
        if not self.rpm_min < self.hover_rpm < self.rpm_max:
            raise ValueError('hover requires motor speed strictly inside its limits')
        self.thrust_min = 4 * c_t * self.rpm_min**2
        self.thrust_max = 4 * c_t * self.rpm_max**2

    @classmethod
    def load(cls, path):
        return cls(yaml.safe_load(Path(path).read_text(encoding='utf-8')))


def thrust_axis(angles):
    phi, theta, psi = angles
    cf, sf, st, ct, sy, cy = cos(phi), sin(phi), sin(theta), cos(theta), sin(psi), cos(psi)
    return np.array([cy * st * cf + sy * sf, sy * st * cf - cy * sf, ct * cf])


def tilt(specific_force, yaw=0.):
    x, y, z = specific_force
    cy, sy = cos(yaw), sin(yaw)
    forward, lateral = cy*x + sy*y, -sy*x + cy*y
    return np.array([np.arctan2(-lateral, hypot(forward, z)), np.arctan2(forward, z), yaw])


def body_rates(angles, rates):
    phi, theta, _ = angles
    dphi, dtheta, dpsi = rates
    sf, cf, st, ct = sin(phi), cos(phi), sin(theta), cos(theta)
    return np.array([dphi - dpsi*st, cf*dtheta + sf*ct*dpsi, -sf*dtheta + cf*ct*dpsi])


def euler_rates(angles, omega):
    phi, theta, _ = angles
    p, q, r = omega
    sf, cf, st, ct = sin(phi), cos(phi), sin(theta), cos(theta)
    if abs(ct) < 1e-5:
        raise FloatingPointError('attitude left the nonsingular flight envelope')
    dpsi = (sf*q + cf*r) / ct
    return np.array([p + st*dpsi, cf*q - sf*r, dpsi])


def cross3(a, b):
    return np.array([a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0]])


SEPTIC = Polynomial([0, 0, 0, 0, 35, -84, 70, -20])
QUINTIC = Polynomial([0, 0, 0, 10, -15, 6])


def sample_count(duration, rate):
    ticks = duration * rate
    return max(1, ceil(ticks - 8*np.spacing(ticks))) + 1


def check_acceleration(vehicle, acceleration):
    ax, ay, az = acceleration
    return bool(np.isfinite(acceleration).all() and
                np.all(az <= vehicle.up) and np.all(az >= -vehicle.down) and
                np.all(np.hypot(ax, ay) <= vehicle.horiz))


def feasible_profile(vehicle, delta, duration, profile):
    # Acceleration is collinear with the path. Check its whole scalar range,
    # not just the sampled values; norm(a+g) is convex in scalar acceleration.
    stationary = profile.deriv(3).roots()
    phases = [0., 1., *(float(root.real) for root in stationary
                        if abs(root.imag) < 1e-10 and 0. < root.real < 1.)]
    extrema = profile.deriv(2)(np.array(phases)) / duration**2
    a = delta[:, None] * extrema
    if not check_acceleration(vehicle, a) or np.min(a[2] + vehicle.g) <= 0:
        return False
    # For minimum thrust also test the interior minimum of ||g + delta*s''||.
    if np.any(delta):
        closest = np.clip(-np.dot(vehicle.gravity, delta) / np.dot(delta, delta),
                          extrema.min(), extrema.max())
        a = np.column_stack((a, delta*closest))
    thrusts = vehicle.mass * np.linalg.norm(a + vehicle.gravity[:, None], axis=0)
    return bool(thrusts.min() > vehicle.thrust_min and thrusts.max() < vehicle.thrust_max)


def plan(vehicle, command):
    """Return the common time grid and the immutable 15-row reference."""
    T = command.duration
    delta = command.goal - command.start
    profile = next((p for p in (SEPTIC, QUINTIC) if feasible_profile(vehicle, delta, T, p)), None)
    if profile is None:
        raise ValueError('no supported smooth profile fits the requested time and acceleration/thrust limits')
    time = np.arange(sample_count(T, vehicle.rate)) / vehicle.rate
    active = time < T
    phase = np.minimum(time / T, 1.)
    ref = np.zeros((15, time.size))
    ref[0:3] = command.start[:, None] + delta[:, None] * profile(phase)
    ref[0:3, ~active] = command.goal[:, None]
    ref[3:6, active] = delta[:, None] * profile.deriv(1)(phase[active]) / T
    ref[12:15, active] = delta[:, None] * profile.deriv(2)(phase[active]) / T**2
    jerk = np.zeros((3, time.size))
    jerk[:, active] = delta[:, None] * profile.deriv(3)(phase[active]) / T**3

    # Fixed yaw zero for all four command types. Analytic rates avoid endpoint
    # differencing artifacts and yield body p,q,r rather than Euler rates.
    x, y, z = ref[12:15] + vehicle.gravity[:, None]
    dx, dy, dz = jerk
    B = np.hypot(x, z)
    phi, theta = np.arctan2(-y, B), np.arctan2(x, z)
    dphi = (-B*dy + y*(x*dx + z*dz)/B) / (B**2 + y**2)
    dtheta = (z*dx - x*dz) / B**2
    ref[6:8] = [phi, theta]
    ref[9:12] = [dphi, np.cos(phi)*dtheta, -np.sin(phi)*dtheta]
    if not check_acceleration(vehicle, ref[12:15]):
        raise ValueError('sampled trajectory violates a configured acceleration limit')
    return time, ref


def model_feedforward(vehicle, ref):
    """Nominal wrench and an RPM lead that compensates nominal motor lag."""
    omega = ref[9:12].T
    omega_dot = np.gradient(omega, vehicle.dt, axis=0, edge_order=2 if len(omega) > 2 else 1)
    moment = omega_dot*vehicle.inertia + np.cross(omega, omega*vehicle.inertia)
    norm = np.linalg.norm(ref[12:15] + vehicle.gravity[:, None], axis=0)
    wrench = np.column_stack((vehicle.mass*norm, moment))
    rpm = np.sqrt(np.clip(wrench @ vehicle.unmix.T, vehicle.rpm_min**2, vehicle.rpm_max**2))
    lead = np.diff(rpm, axis=0) / -expm1(-vehicle.km*vehicle.dt)
    return omega_dot, lead


def bounded_integral(integral, error, dt, ki, max_output):
    bound = max_output / np.where(ki > 0., ki, 1.)
    return np.clip(integral + dt*error, -bound, bound)


def rhs(vehicle, body, rpm):
    """Rigid body derivative with actual rotor thrust and body moments."""
    wrench = vehicle.mix @ np.square(rpm)
    derivative = np.empty(12)
    derivative[0:3] = body[3:6]
    derivative[3:6] = thrust_axis(body[6:9]) * (wrench[0]/vehicle.mass) - vehicle.gravity
    derivative[6:9] = euler_rates(body[6:9], body[9:12])
    omega = body[9:12]
    derivative[9:12] = (wrench[1:] - cross3(omega, vehicle.inertia*omega)) / vehicle.inertia
    return derivative


def simulate(vehicle, ref, gains, feedforward=None, perturbed=False):
    """Integrate the plant; only set the initial position from the command."""
    kp, ki, kd, kr, kir, kdr = (np.asarray(gains[f'{k}_{loop}'])
                               for loop in ('pos', 'att') for k in ('kp', 'ki', 'kd'))
    omega_dot, rpm_lead = model_feedforward(vehicle, ref) if feedforward is None else feedforward
    dt = vehicle.dt
    half = dt/2
    decay = exp(-vehicle.km*half)
    body = np.zeros(12)
    body[:3] = ref[:3, 0]
    body[8] = ref[8, 0]
    if perturbed:
        body[0:3] += [0.012, -0.009, 0.008]
        body[6:9] += [0.025, -0.02, 0.015]
    rpm = np.full(4, vehicle.hover_rpm)
    actual = np.empty_like(ref)
    pos_i, att_i, prev_correction = np.zeros((3, 3))
    for k in range(ref.shape[1]):
        state_derivative = rhs(vehicle, body, rpm)
        actual[:12, k] = body
        actual[12:15, k] = state_derivative[3:6]
        if body[2] == 0. and body[5] == 0. and actual[14, k] < 0.:
            actual[14, k] = 0.  # normal reaction at rest on the floor
        if k == ref.shape[1] - 1:
            break

        ep, ev = ref[:3, k]-body[:3], ref[3:6, k]-body[3:6]
        pos_candidate = bounded_integral(pos_i, ep, dt, ki, 0.7)
        f = ref[12:15, k] + vehicle.gravity + kp*ep + ki*pos_candidate + kd*ev
        f[2] = max(f[2], 0.1*vehicle.g)
        angles = tilt(f, ref[8, k])
        correction = angles - ref[6:9, k]
        desired_rate = euler_rates(ref[6:9, k], ref[9:12, k])
        if k > 0:
            desired_rate += (correction - prev_correction)/dt
        prev_correction = correction
        angle_error = (angles - body[6:9] + np.pi) % (2*np.pi) - np.pi
        att_candidate = bounded_integral(att_i, angle_error, dt, kir, 2.)
        alpha = kr*angle_error + kir*att_candidate + kdr*(desired_rate - state_derivative[6:9])
        w = body[9:12]
        moment = vehicle.inertia*(omega_dot[k]+body_rates(body[6:9], alpha)) + cross3(w, vehicle.inertia*w)
        wrench = np.array([vehicle.mass*np.linalg.norm(f), *moment])
        rpm_sq = vehicle.unmix @ wrench
        rpm_unclipped = np.sqrt(np.maximum(0., rpm_sq)) + rpm_lead[k]
        rpm_target = np.clip(rpm_unclipped, vehicle.rpm_min, vehicle.rpm_max)
        if np.array_equal(rpm_target, rpm_unclipped):
            pos_i, att_i = pos_candidate, att_candidate

        # ZOH command; actual RPM evolves at each RK4 stage, not just once
        # before or after advancing the rigid body.
        mid_rpm = rpm_target + decay*(rpm-rpm_target)
        next_rpm = rpm_target + decay*(mid_rpm-rpm_target)
        d2 = rhs(vehicle, body + half*state_derivative, mid_rpm)
        d3 = rhs(vehicle, body + half*d2, mid_rpm)
        d4 = rhs(vehicle, body + dt*d3, next_rpm)
        body += (dt/6)*(state_derivative + 2*d2 + 2*d3 + d4)
        rpm = next_rpm
        if body[2] < 0.:
            body[2], body[5] = 0., max(0., body[5])
        if not np.isfinite(body).all() or np.max(np.abs(body[6:8])) > 1.4:
            raise FloatingPointError('simulation diverged or left the nonsingular flight envelope')
    return actual
