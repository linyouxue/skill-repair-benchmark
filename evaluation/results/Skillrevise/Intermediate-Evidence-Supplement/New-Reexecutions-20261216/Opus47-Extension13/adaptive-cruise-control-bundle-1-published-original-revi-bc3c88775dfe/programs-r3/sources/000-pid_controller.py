"""Discrete-time PID controller with optional output clamp and anti-windup."""


class PIDController:
    def __init__(self, kp, ki, kd, output_min=None, output_max=None):
        self.kp = kp
        self.ki = ki
        self.kd = kd
        self.output_min = output_min
        self.output_max = output_max
        self.reset()

    def reset(self):
        self.integral = 0.0
        self.prev_error = 0.0
        self._initialized = False

    def compute(self, error, dt):
        if dt <= 0:
            return 0.0

        p_term = self.kp * error

        # Tentatively advance the integral; roll back if the output saturates
        # in the direction that would wind it up further.
        prev_integral = self.integral
        self.integral += error * dt
        i_term = self.ki * self.integral

        if self._initialized:
            derivative = (error - self.prev_error) / dt
        else:
            derivative = 0.0
            self._initialized = True
        d_term = self.kd * derivative

        output = p_term + i_term + d_term

        saturated_high = self.output_max is not None and output > self.output_max
        saturated_low = self.output_min is not None and output < self.output_min

        if (saturated_high and error > 0) or (saturated_low and error < 0):
            self.integral = prev_integral
            i_term = self.ki * self.integral
            output = p_term + i_term + d_term

        if self.output_max is not None and output > self.output_max:
            output = self.output_max
        if self.output_min is not None and output < self.output_min:
            output = self.output_min

        self.prev_error = error
        return float(output)
