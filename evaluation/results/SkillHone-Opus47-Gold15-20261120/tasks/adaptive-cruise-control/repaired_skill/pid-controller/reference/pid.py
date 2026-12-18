"""Minimal discrete-time PID controller with optional output limits and anti-windup.

Copy or adapt this module when a task specifies the conventional PID interface:

    PIDController(kp, ki, kd).compute(error, dt) -> float

Notes:
- The optional limits may be supplied to the constructor or assigned afterwards
  (``ctl.output_min = -8.0``), so both call styles work.
- ``reset()`` must be called whenever the meaning of ``error`` changes (mode switch,
  new feedback source, setpoint change).
"""


class PIDController:
    def __init__(self, kp, ki, kd, output_min=None, output_max=None):
        self.kp = float(kp)
        self.ki = float(ki)
        self.kd = float(kd)
        self.output_min = output_min
        self.output_max = output_max
        self.reset()

    def reset(self):
        """Clear integral and derivative memory."""
        self.integral = 0.0
        self.prev_error = 0.0
        self._initialized = False

    def compute(self, error, dt):
        """Return the control output for ``error`` over a step of ``dt`` seconds."""
        error = float(error)
        dt = float(dt)

        p_term = self.kp * error

        self.integral += error * dt
        i_term = self.ki * self.integral

        if self._initialized and dt > 0:
            derivative = (error - self.prev_error) / dt
        else:
            derivative = 0.0  # no history yet: never emit a derivative kick on step one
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
            # Back-calculation: the clamped step could not act, so withdraw its integral share.
            self.integral -= error * dt

        return float(output)
