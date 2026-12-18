"""Instance-free ACC building blocks: PID, controller modes, and a log-driven simulation loop.

No scenario numbers, set speeds, gains or datasets are baked in: everything comes from
the ``config`` you pass. Adapt the field names to the config schema you were given.

Expected config shape (nested dict, e.g. loaded from a YAML file):

    {
      "vehicle":      {"max_acceleration": ..., "max_deceleration": ...},
      "acc_settings": {"set_speed": ..., "time_headway": ..., "min_distance": ...,
                       "emergency_ttc_threshold": ...},
      "pid_speed":    {"kp": ..., "ki": ..., "kd": ...},
      "pid_distance": {"kp": ..., "ki": ..., "kd": ...},
      "simulation":   {"dt": ...},
    }

Callers decide *where* gains come from (base config vs. a tuning results file); this module
just uses whatever is in the dict it was handed.
"""

import math


class PIDController:
    """Discrete-time PID with output limits and back-calculation anti-windup."""

    def __init__(self, kp, ki, kd, output_min=None, output_max=None):
        self.kp, self.ki, self.kd = float(kp), float(ki), float(kd)
        self.output_min = output_min
        self.output_max = output_max
        self.reset()

    def reset(self):
        self.integral = 0.0
        self.prev_error = 0.0
        self._initialized = False

    def compute(self, error, dt):
        p_term = self.kp * error

        self.integral += error * dt
        i_term = self.ki * self.integral

        derivative = (error - self.prev_error) / dt if (self._initialized and dt > 0) else 0.0
        d_term = self.kd * derivative
        self.prev_error = error
        self._initialized = True

        output = p_term + i_term + d_term
        unclamped = output
        if self.output_min is not None:
            output = max(output, self.output_min)
        if self.output_max is not None:
            output = min(output, self.output_max)
        if output != unclamped and dt > 0:
            self.integral -= error * dt
        return float(output)


def _missing(value):
    """True for every representation a missing CSV cell can take after a round trip."""
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    if isinstance(value, str) and value.strip() == "":
        return True
    return False


def to_float_or_none(value):
    """Normalise a sensor cell to a float, or None when it is missing."""
    if _missing(value):
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(value) else value


class AdaptiveCruiseControl:
    """Cruise / follow / emergency controller.

    ``compute`` returns ``(acceleration_cmd, mode, distance_error)``; ``distance_error`` is
    ``None`` whenever a gap is not meaningful (no lead vehicle).
    """

    def __init__(self, config):
        veh = config["vehicle"]
        acc = config["acc_settings"]
        pid_s = config["pid_speed"]
        pid_d = config["pid_distance"]

        self.max_accel = float(veh["max_acceleration"])
        self.max_decel = float(veh["max_deceleration"])
        self.set_speed = float(acc["set_speed"])
        self.time_headway = float(acc["time_headway"])
        self.min_distance = float(acc["min_distance"])
        self.ttc_threshold = float(acc["emergency_ttc_threshold"])

        self.speed_pid = PIDController(
            pid_s["kp"], pid_s["ki"], pid_s["kd"],
            output_min=self.max_decel, output_max=self.max_accel,
        )
        self.distance_pid = PIDController(
            pid_d["kp"], pid_d["ki"], pid_d["kd"],
            output_min=self.max_decel, output_max=self.max_accel,
        )

        self.mode = None

    # -- helpers ---------------------------------------------------------
    def safe_distance(self, speed):
        """Headway law evaluated on the ego's own speed."""
        return speed * self.time_headway + self.min_distance

    @staticmethod
    def time_to_collision(distance, ego_speed, lead_speed):
        rel = ego_speed - lead_speed
        if rel <= 0 or distance is None:
            return None
        return max(distance, 0.0) / rel

    def _enter(self, mode):
        """Reset controller state exactly once per mode transition."""
        if self.mode != mode:
            self.speed_pid.reset()
            self.distance_pid.reset()
            self.mode = mode

    # -- control ---------------------------------------------------------
    def compute(self, ego_speed, lead_speed, distance, dt):
        ego_speed = 0.0 if ego_speed is None else float(ego_speed)
        lead_speed = to_float_or_none(lead_speed)
        distance = to_float_or_none(distance)

        # No lead vehicle -> hold the set speed.
        if lead_speed is None or distance is None:
            self._enter("cruise")
            accel = self.speed_pid.compute(self.set_speed - ego_speed, dt)
            return accel, "cruise", None

        distance_error = distance - self.safe_distance(ego_speed)
        ttc = self.time_to_collision(distance, ego_speed, lead_speed)

        # Safety mode first: it is a superset condition of following.
        if ttc is not None and ttc < self.ttc_threshold:
            self._enter("emergency")
            self.distance_pid.compute(distance_error, dt)  # keep the integrator aware, output unused
            return self.max_decel, "emergency", distance_error

        self._enter("follow")
        accel_distance = self.distance_pid.compute(distance_error, dt)

        # Never drive faster than the cruise loop would on its own.
        accel_speed = self.speed_pid.compute(self.set_speed - ego_speed, dt)
        accel = min(accel_distance, accel_speed)
        accel = max(self.max_decel, min(self.max_accel, accel))
        return float(accel), "follow", distance_error


def simulate(config, lead_rows, ego_speed=None, seed_gap_from_log=True):
    """Run one simulation.

    ``lead_rows`` is an iterable of dicts with at least ``time``, ``lead_speed`` and
    ``distance`` keys (missing values allowed). Returns a list of result rows with the
    columns ``time, ego_speed, acceleration_cmd, mode, distance_error, distance, ttc``.

    The ego speed is integrated from the controller output. The gap is seeded from the
    logged distance on each rising edge of lead detection and propagated from the relative
    motion afterwards, so the controller actually closes the loop.
    """
    dt = float(config["simulation"]["dt"])
    max_accel = float(config["vehicle"]["max_acceleration"])
    max_decel = float(config["vehicle"]["max_deceleration"])

    controller = AdaptiveCruiseControl(config)
    ego = 0.0 if ego_speed is None else float(ego_speed)

    gap = None
    had_lead = False
    results = []

    for row in lead_rows:
        t = float(row["time"])
        lead = to_float_or_none(row.get("lead_speed"))
        logged_gap = to_float_or_none(row.get("distance"))

        if lead is None or logged_gap is None:
            gap, had_lead = None, False
            accel, mode, distance_error = controller.compute(ego, None, None, dt)
            ttc = None
            gap_out = None
        else:
            if not had_lead or gap is None:
                gap = logged_gap if seed_gap_from_log else gap
            accel, mode, distance_error = controller.compute(ego, lead, gap, dt)
            ttc = AdaptiveCruiseControl.time_to_collision(gap, ego, lead)
            gap_out = gap
            had_lead = True

        results.append({
            "time": round(t, 6),
            "ego_speed": ego,
            "acceleration_cmd": accel,
            "mode": mode,
            "distance_error": distance_error,
            "distance": gap_out,
            "ttc": ttc,
        })

        # Integrate once, clamped once, after logging the command that was applied.
        accel_applied = max(max_decel, min(max_accel, accel))
        ego = max(0.0, ego + accel_applied * dt)
        if gap is not None and lead is not None:
            gap += (lead - ego) * dt

    return results
