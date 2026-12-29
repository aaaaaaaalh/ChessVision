"""Offline command interface. No serial port is opened."""
from math import isfinite


def mock_send(vx, vy, wz):
    """Return the command a simulated chassis would receive."""
    if not all(isfinite(v) for v in (vx, vy, wz)):
        raise ValueError("Non-finite velocity")
    return {"vx": vx, "vy": vy, "wz": wz}
