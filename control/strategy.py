"""Baseline policy for simulated observations."""
from math import hypot


def select_target(pieces, team):
    """Choose the highest-scoring friendly piece, breaking ties by distance."""
    if team not in ("red", "white"):
        raise ValueError("Expected red or white")
    return max(
        (p for p in pieces if p["team"] == team),
        key=lambda p: (p["score"], -hypot(p["x"], p["y"])),
        default=None,
    )
