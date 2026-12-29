"""Run a hardware-free ChessVision approach demo."""
import argparse
from math import hypot

from control.communication import mock_send
from control.motion import wheel_speeds
from control.planning import approach
from control.strategy import select_target
from simulation.generator import generate_pieces
from simulation.simulator import Robot


def demo(team, seed):
    pieces = generate_pieces(seed)
    robot = Robot()
    # Example geometry only. Replace with measurements before physical tests.
    geometry = dict(radius=0.04, half_length=0.08, half_width=0.09)
    for step in range(101):
        target = select_target(robot.observe(pieces), team)
        velocity = approach(target)
        command = mock_send(*velocity)
        if step in (0, 100):
            if target is None:
                print("No friendly target. Stopped.")
                break
            distance = hypot(target["x"], target["y"])
            print(f"t={step / 10:.1f}s  team={team}  score={target['score']}  "
                  f"distance={distance:.1f}mm  speed={hypot(*velocity[:2]):.4f}m/s")
        if step == 0:
            speeds = wheel_speeds(*velocity, **geometry)
            print("Initial wheel speeds (rad/s):", tuple(round(v, 2) for v in speeds))
        if step < 100:
            robot.step(command, dt=0.1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--team", choices=["red", "white"], default="red")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    demo(args.team, args.seed)
