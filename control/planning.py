"""Straight-line approach only. No pushing or obstacle avoidance yet."""
from math import hypot


def approach(target, stop_mm=200.0, max_mps=0.3):
    """Convert a robot-relative target in mm into (vx, vy, wz) in m/s and rad/s."""
    if stop_mm < 0 or max_mps < 0:
        raise ValueError("Expected nonnegative limits")
    if target is None:
        return (0.0, 0.0, 0.0)
    x, y = target["x"], target["y"]
    distance = hypot(x, y)
    if distance <= stop_mm + 0.5:  # 0.5 mm tolerance for discrete updates
        return (0.0, 0.0, 0.0)
    speed = min(max_mps, (distance - stop_mm) / 1000)
    return (speed * x / distance, speed * y / distance, 0.0)
