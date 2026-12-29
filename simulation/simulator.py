"""Ideal, fixed-heading translation in mm. No collision or camera model."""
from dataclasses import dataclass


@dataclass
class Robot:
    x: float = -800.0
    y: float = 0.0

    def observe(self, pieces):
        """Return the same robot-frame structure expected from vision."""
        return [dict(p, x=p["x"] - self.x, y=p["y"] - self.y) for p in pieces]

    def step(self, command, dt):
        if command["wz"] != 0 or dt <= 0:
            raise ValueError("Demo requires a fixed heading and a positive time step")
        self.x += command["vx"] * dt * 1000
        self.y += command["vy"] * dt * 1000
