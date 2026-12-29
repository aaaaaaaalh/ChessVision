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


def calibrate(pixels, coordinates):
    """Fit pixel -> mm on one plane. Return H and maximum reprojection error in mm."""
    import cv2
    import numpy as np

    src, dst = (np.asarray(a, dtype=np.float64) for a in (pixels, coordinates))
    if (src.shape != dst.shape or src.ndim != 2 or src.shape[1] != 2 or len(src) < 4
            or not np.isfinite(src).all() or not np.isfinite(dst).all()):
        raise ValueError("Need at least four finite, paired 2D points")
    h, _ = cv2.findHomography(src, dst, 0)
    if h is None or not np.isfinite(h).all() or np.linalg.matrix_rank(h) < 3:
        raise ValueError("Degenerate plane calibration")
    predicted = np.array([pixel_to_robot(x, y, h) for x, y in src])
    return h.tolist(), float(np.linalg.norm(predicted - dst, axis=1).max())
