#!/usr/bin/env python3
"""Leaky integrator with anti-windup and an explicit sign convention.

Reusable and plant-agnostic: gains, caps and dimensions are arguments.

Sign convention used here (the one that works with a standard LQR/MPC
correction ``u = u_ref - K(x - x_ref)``):

    e = x_ref - x_measured

and the integrator accumulates ``+ c * dt * e``, so a persistently *low*
measurement produces a positive integral push -- the same direction the
proportional feedback pushes. Flip ``sign`` if your error is defined the other
way round, and use ``integral_sign_test`` to confirm rather than reasoning it
out.
"""

from __future__ import annotations

import numpy as np


class LeakyIntegrator:
    """Per-actuator leaky integrator with clamping and saturation freeze.

    Parameters
    ----------
    size : int
        Number of actuators (entries in the control vector).
    c : float
        Integral gain. One-step increment is ``c * dt * e``.
    gamma : float
        Leak factor in (0, 1]. ``1.0`` is a pure integrator.
    cap : float
        Symmetric clamp on the integral term. Set from actuator authority.
    sign : float
        ``+1`` with ``e = x_ref - x``; ``-1`` if the caller passes the opposite
        error convention.
    """

    def __init__(self, size, c, gamma=0.99, cap=None, sign=+1.0):
        if not 0.0 < gamma <= 1.0:
            raise ValueError("gamma must be in (0, 1]")
        if c < 0.0:
            raise ValueError("c must be non-negative")
        self.size = int(size)
        self.c = float(c)
        self.gamma = float(gamma)
        self.cap = np.inf if cap is None else float(cap)
        self.sign = float(sign)
        self.state = np.zeros(self.size)

    def update(self, error, dt, saturated=False):
        """Advance one step and return the integral term.

        When ``saturated`` is True and the increment would push further into the
        saturated direction, the integration is frozen for that step (the leak
        still applies).
        """
        error = np.broadcast_to(np.asarray(error, dtype=float), (self.size,))
        increment = self.sign * self.c * dt * error
        if saturated:
            increment = np.where(np.sign(increment) == np.sign(self.state),
                                 0.0, increment)
        self.state = self.gamma * self.state + increment
        self.state = np.clip(self.state, -self.cap, self.cap)
        return self.state.copy()

    def reset(self, value=0.0):
        self.state = np.full(self.size, float(value))


def integral_sign_test(plant_step, x0, u_ref, x_ref, indices, dt,
                       c=0.05, gamma=0.99, n_steps=200, sign=+1.0):
    """Empirically confirm the sign that reduces a sustained error.

    Applies a small *constant* offset to entries ``indices`` of ``x0`` and
    integrates until the error changes sign, returning the sign that reduced
    ``|error|``. If the returned sign differs from the one you are using, your
    convention is inverted.

    ``plant_step(x, u)`` must return the next state of the (noise-free) plant.
    """
    x = np.asarray(x0, dtype=float).copy()
    x = x.copy()
    x[indices] = x[indices] - 0.01 * np.maximum(np.abs(x[indices]), 1.0)
    err0 = np.linalg.norm(x[indices] - np.asarray(x_ref, dtype=float)[indices])

    results = {}
    for s in (+1.0, -1.0):
        xx = x.copy()
        integ = LeakyIntegrator(len(u_ref), c=c, gamma=gamma, sign=s)
        for _ in range(n_steps):
            e = np.asarray(x_ref, dtype=float) - xx
            u = np.asarray(u_ref, dtype=float) + integ.update(e, dt)
            xx = np.asarray(plant_step(xx, u), dtype=float)
        e_sel = np.asarray(x_ref, dtype=float)[indices]
        results[s] = np.linalg.norm(xx[indices] - e_sel)

    best = min(results, key=results.get)
    print(f"initial error {err0:.4g}; with +1 -> {results[+1.0]:.4g}, "
          f"with -1 -> {results[-1.0]:.4g}; use sign={best:+.0f}")
    return best


if __name__ == "__main__":
    # Self-tests on an arbitrary stable first-order plant.
    dt = 0.01
    a, b = -2.0, 1.5

    def plant_step(x, u):
        return x + dt * (a * x + b * u)

    x_ref = np.array([1.0])
    u_ref = np.array([-a / b * 1.0])       # equilibrium input for x_ref

    # 1. Accumulating a persistent negative-as-measurement error must yield a
    #    positive integral term (the correcting direction).
    integ = LeakyIntegrator(1, c=0.5, gamma=1.0, cap=10.0)
    for _ in range(100):
        term = integ.update(np.array([0.2]), dt)   # ref - meas = +0.2
    assert term[0] > 0, term

    # 2. Leak alone decays toward zero from a non-zero state without error.
    leaky = LeakyIntegrator(1, c=0.0, gamma=0.9)
    leaky.state = np.array([5.0])
    seq = [leaky.update(np.array([0.0]), dt)[0] for _ in range(50)]
    assert seq[0] < 5.0 and seq[-1] < 0.1, seq[:3] + seq[-3:]

    # 3. Clamp holds.
    clamped = LeakyIntegrator(1, c=100.0, gamma=1.0, cap=0.05)
    for _ in range(50):
        v = clamped.update(np.array([1.0]), dt)
    assert abs(v[0]) <= 0.05 + 1e-12, v

    # 4. Saturation freeze stops the state growing further into saturation.
    frozen = LeakyIntegrator(1, c=1.0, gamma=1.0, cap=1e6)
    for _ in range(10):
        v = frozen.update(np.array([1.0]), dt)
    before = v[0]
    for _ in range(10):
        v = frozen.update(np.array([1.0]), dt, saturated=True)
    assert np.isclose(v[0], before), (before, v[0])

    # 5. Sign test recovers the working convention.
    s = integral_sign_test(plant_step, np.array([0.0]), u_ref, x_ref, [0], dt,
                           c=0.5, gamma=1.0, n_steps=400)
    assert s == +1.0, s

    print("OK")
