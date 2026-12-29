"""Local planning for a field-aligned mecanum chassis. Distances in mm."""
from math import hypot, dist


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


def behind(piece, goal, offset):
    """Compute the staging position and unit push direction."""
    dx, dy = goal[0] - piece[0], goal[1] - piece[1]
    size = hypot(dx, dy)
    if not size:
        raise ValueError("Target already at goal")
    ux, uy = dx / size, dy / size
    return (piece[0] - offset * ux, piece[1] - offset * uy), (ux, uy)


def steer(start, finish, obstacles, speed):
    """Detour around the first blocking disc on a straight segment."""
    x, y = start
    dx, dy = finish[0] - x, finish[1] - y
    length = hypot(dx, dy)
    if length < 1:
        return 0., 0., 0.
    ux, uy = dx / length, dy / length
    for ox, oy, radius in sorted(obstacles, key=lambda o: dist(start, o[:2])):
        forward = (ox - x) * ux + (oy - y) * uy
        side = (oy - y) * ux - (ox - x) * uy
        if 0 < forward < length and abs(side) < radius:
            shift = (radius + 35) * (-1 if side > 0 else 1)
            dx, dy = ox - x - uy * shift, oy - y + ux * shift
            break
    scale = min(0.005, speed / max(1, hypot(dx, dy)))
    return dx * scale, dy * scale, 0.
