import unittest
from math import dist
from types import SimpleNamespace

from control.communication import mock_send
from control.motion import wheel_speeds
from control.planning import approach
from control.strategy import select_target
from simulation.generator import generate_pieces
from simulation.simulator import Robot
from vision.detector import detect
from vision.localization import pixel_to_robot


class DemoTests(unittest.TestCase):
    def test_layout(self):
        for seed in range(20):
            pieces = generate_pieces(seed)
            self.assertEqual(pieces, generate_pieces(seed))
            self.assertEqual(len(pieces), 32)
            for team in ("red", "white"):
                own = [p for p in pieces if p["team"] == team]
                self.assertEqual(len(own), 16)
                self.assertEqual(sum(p["score"] for p in own), 45)
            points = [(p["x"], p["y"]) for p in pieces]
            for i, point in enumerate(points):
                self.assertLessEqual(max(map(abs, point)) + 33.5, 300)
                for other in points[:i]:
                    self.assertGreaterEqual(dist(point, other), 67)

    def test_target_and_stop(self):
        pieces = [dict(team="red", score=5, x=x, y=0) for x in (700, 350)]
        pieces.append(dict(team="white", score=10, x=100, y=0))
        self.assertEqual(select_target(pieces, "red")["x"], 350)
        self.assertEqual(approach(select_target([], "white")), (0, 0, 0))
        with self.assertRaises(ValueError):
            mock_send(float("nan"), 0, 0)

    def test_approach_both_teams(self):
        for team in ("red", "white"):
            robot = Robot()
            pieces = generate_pieces(42)
            for _ in range(100):
                target = select_target(robot.observe(pieces), team)
                self.assertEqual(target["score"], 10)
                robot.step(mock_send(*approach(target)), 0.1)
            target = select_target(robot.observe(pieces), team)
            self.assertAlmostEqual(dist((0, 0), (target["x"], target["y"])), 200, delta=0.5)
            self.assertEqual(approach(target), (0, 0, 0))

    def test_mecanum(self):
        geom = dict(radius=0.05, half_length=0.1, half_width=0.1)
        self.assertEqual(wheel_speeds(1, 0, 0, **geom), (20, 20, 20, 20))
        self.assertEqual(wheel_speeds(0, 1, 0, **geom), (-20, 20, 20, -20))
        self.assertEqual(wheel_speeds(0, 0, 1, **geom), (-4, 4, -4, 4))

    def test_projection(self):
        matrix = [[0, -2, 600], [-2, 0, 640], [0, 0, 1]]
        self.assertEqual(pixel_to_robot(350, 100, matrix), (400, -60))
        with self.assertRaises(ValueError):
            pixel_to_robot(0, 0, matrix[:2] + [[0, 1, 0]])

    def test_detector_adapter(self):
        boxes = SimpleNamespace(
            xywh=SimpleNamespace(tolist=lambda: [[22, 11, 5, 5]]),
            cls=SimpleNamespace(tolist=lambda: [3]),
            conf=SimpleNamespace(tolist=lambda: [0.9]),
        )
        model = SimpleNamespace(predict=lambda **kwargs: [SimpleNamespace(boxes=boxes)])
        self.assertEqual(detect(model, None), [
            dict(u=22, v=11, class_id=3, confidence=0.9)
        ])
