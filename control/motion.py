"""X-pattern mecanum wheels. Geometry in metres, velocities in SI units."""


from math import isfinite


def wheel_speeds(vx, vy, wz, *, radius, half_length, half_width):
    """Return wheel speeds in rad/s, ordered front left/right, rear left/right."""
    if not all(map(isfinite, (vx, vy, wz, radius, half_length, half_width))):
        raise ValueError("Non-finite mecanum input")
    if min(radius, half_length, half_width) <= 0:
        raise ValueError("Wheel radius and chassis dimensions must be positive")
    spin = (half_length + half_width) * wz
    return (
        (vx - vy - spin) / radius,
        (vx + vy + spin) / radius,
        (vx + vy - spin) / radius,
        (vx - vy + spin) / radius,
    )


def limited_wheels(vx, vy, wz, *, limit, **geometry):
    """Scale together to preserve direction when one wheel saturates."""
    if not isfinite(limit) or limit <= 0:
        raise ValueError("Expected a positive wheel speed limit")
    wheels = wheel_speeds(vx, vy, wz, **geometry)
    scale = limit / max(limit, *map(abs, wheels))
    return tuple(v * scale for v in wheels)


def chassis_velocity(wheels, *, radius, half_length, half_width):
    fl, fr, rl, rr = wheels
    k = radius / 4
    return (k * (fl + fr + rl + rr), k * (-fl + fr + rl - rr),
            k * (-fl + fr - rl + rr) / (half_length + half_width))


class PID:
    """One instance per encoded wheel. Output is a normalized signed duty cycle."""
    def __init__(self, kp, ki, kd):
        self.kp, self.ki, self.kd = kp, ki, kd
        self.reset()

    def reset(self):
        self.integral, self.previous = 0., None

    def update(self, target, measured, dt):
        if dt <= 0 or not all(map(isfinite, (target, measured, dt))):
            raise ValueError("Invalid PID sample")
        error = target - measured
        derivative = 0 if self.previous is None else (error - self.previous) / dt
        self.previous = error
        candidate = self.integral + self.ki * error * dt
        output = self.kp * error + candidate + self.kd * derivative
        if abs(output) <= 1 or output * error < 0:
            self.integral = candidate
        return min(1., max(-1., output))
