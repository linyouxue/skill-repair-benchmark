"""Adaptive Cruise Control: cruise / follow / emergency mode switching."""

from pid_controller import PIDController


class AdaptiveCruiseControl:
    def __init__(self, config):
        acc = config['acc_settings']
        veh = config['vehicle']
        self.set_speed = float(acc['set_speed'])
        self.time_headway = float(acc['time_headway'])
        self.min_distance = float(acc['min_distance'])
        self.ttc_threshold = float(acc['emergency_ttc_threshold'])

        self.max_accel = float(veh['max_acceleration'])
        self.min_accel = float(veh['max_deceleration'])

        s = config['pid_speed']
        d = config['pid_distance']
        self.pid_speed = PIDController(s['kp'], s['ki'], s['kd'],
                                       output_min=self.min_accel,
                                       output_max=self.max_accel)
        self.pid_distance = PIDController(d['kp'], d['ki'], d['kd'],
                                          output_min=self.min_accel,
                                          output_max=self.max_accel)

        self.prev_mode = None

    def _desired_gap(self, ego_speed):
        return self.min_distance + self.time_headway * ego_speed

    def compute(self, ego_speed, lead_speed, distance, dt):
        lead_present = lead_speed is not None and distance is not None

        if not lead_present:
            mode = 'cruise'
        else:
            rel_speed = ego_speed - lead_speed  # positive = closing
            if rel_speed > 1e-6:
                ttc = distance / rel_speed
            else:
                ttc = float('inf')
            if ttc < self.ttc_threshold and rel_speed > 0:
                mode = 'emergency'
            else:
                mode = 'follow'

        if mode != self.prev_mode:
            self.pid_speed.reset()
            self.pid_distance.reset()
        self.prev_mode = mode

        speed_error = self.set_speed - ego_speed
        speed_cmd = self.pid_speed.compute(speed_error, dt)

        if mode == 'cruise':
            accel_cmd = speed_cmd
            distance_error = None
        elif mode == 'emergency':
            accel_cmd = self.min_accel
            distance_error = distance - self._desired_gap(ego_speed)
        else:  # follow
            desired_gap = self._desired_gap(ego_speed)
            distance_error = distance - desired_gap
            dist_cmd = self.pid_distance.compute(distance_error, dt)
            accel_cmd = min(dist_cmd, speed_cmd)

        if accel_cmd > self.max_accel:
            accel_cmd = self.max_accel
        if accel_cmd < self.min_accel:
            accel_cmd = self.min_accel

        return float(accel_cmd), mode, distance_error
