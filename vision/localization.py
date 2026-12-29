"""Map undistorted piece centers onto the calibrated piece-top plane."""
from math import isfinite


def pixel_to_robot(u, v, homography):
    """Apply a 3x3 pixel-to-robot homography. Return (forward_mm, left_mm)."""
    a, b, c = homography
    w = c[0] * u + c[1] * v + c[2]
    if abs(w) < 1e-9:
        raise ValueError("Point projects to infinity")
    x = (a[0] * u + a[1] * v + a[2]) / w
    y = (b[0] * u + b[1] * v + b[2]) / w
    if not (isfinite(x) and isfinite(y)):
        raise ValueError("Invalid projection")
    return float(x), float(y)
