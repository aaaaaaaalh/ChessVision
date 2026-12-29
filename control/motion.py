"""X-pattern mecanum wheels. Geometry in metres, velocities in SI units."""


def wheel_speeds(vx, vy, wz, *, radius, half_length, half_width):
    """Return wheel speeds in rad/s, ordered front left/right, rear left/right."""
    if min(radius, half_length, half_width) <= 0:
        raise ValueError("Wheel radius and chassis dimensions must be positive")
    spin = (half_length + half_width) * wz
    return (
        (vx - vy - spin) / radius,
        (vx + vy + spin) / radius,
        (vx + vy - spin) / radius,
        (vx - vy + spin) / radius,
    )
