import unittest
from io import BytesIO
from unittest.mock import MagicMock, patch

from control.communication import Receiver, STOP, encode, decode, send
from control.motion import PID, chassis_velocity, limited_wheels
from control.planning import behind, steer
from control.strategy import Controller, inside
from simulation.generator import synthetic_frame
from simulation.simulator import Match, resolve
from vision.detector import find_pieces, Tracker
from vision.localization import calibrate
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


class SystemTests(unittest.TestCase):
    def test_full_match_and_final_stop(self):
        game = Match(seed=42)
        for _ in range(2401):
            game.step()
        self.assertTrue(game.done)
        self.assertEqual(game.elapsed, 120)
        self.assertGreater(sum(game.scores().values()), 0)
        self.assertTrue(all(v == STOP for v in game.commands.values()))
        self.assertTrue(all(abs(p["x"]) <= 1466.5 and abs(p["y"]) <= 966.5 for p in game.pieces))

    def test_golden_and_render(self):
        game = Match(golden=True)
        for _ in range(1200):
            game.step()
            if game.done:
                break
        self.assertLess(game.elapsed, 60)
        self.assertTrue(any(game.scores().values()))
        self.assertEqual(game.render().shape, (700, 960, 3))

    def test_goal_boundary_and_removed_score(self):
        game = Match()
        p = dict(x=-1300, y=0, team="red", score=5)
        game.pieces = [p]
        self.assertEqual(game.scores()["red"], 5)
        self.assertFalse(inside(dict(p, stacked=True), "red"))
        self.assertFalse(inside(dict(p, team="white"), "red"))
        self.assertFalse(inside(dict(p, x=-1133.5), "red"))
        p["y"] = 266.5
        self.assertEqual(game.scores()["red"], 0)

    def test_contact(self):
        bot = Robot(0, 0)
        p = dict(x=130, y=0)
        resolve([bot], [p])
        self.assertAlmostEqual(p["x"], 143.5)

    def test_no_target_and_stall(self):
        robot = Controller("red")
        p = dict(id=1, x=0, y=0, team="red", score=5)
        robot.update((300, 0), [p], None, 0, 120)
        self.assertEqual(robot.state, "PUSH")
        self.assertEqual(robot.update((300, 0), [], None, .1, 119), STOP)
        robot.update((300, 0), [p], None, 1, 119)
        robot.update((300, 0), [p], None, 3, 117)
        self.assertEqual(robot.state, "RECOVER")
        self.assertEqual(robot.update((300, 0), [], None, 3.1, 0), STOP)

    def test_route_and_detour(self):
        self.assertEqual(behind((0, 0), (-1000, 0), 180)[0], (180, 0))
        self.assertNotEqual(steer((0, 0), (900, 0), [(350, 0, 200)], .4)[1], 0)

    def test_wheel_round_trip_and_pid(self):
        geom = dict(radius=.04, half_length=.08, half_width=.09)
        v = (.2, -.1, .4)
        for actual, expected in zip(chassis_velocity(wheel_speeds(*v, **geom), **geom), v):
            self.assertAlmostEqual(actual, expected)
        wheels = limited_wheels(*v, limit=3, **geom)
        self.assertLessEqual(max(map(abs, wheels)), 3.000001)
        pid = PID(1, .2, 0)
        self.assertEqual(pid.update(100, 0, .1), 1)
        self.assertEqual(pid.update(0, 0, .1), 0)
        with self.assertRaises(ValueError):
            pid.update(1, 0, 0)

    def test_stream_sequence_crc_and_timeout(self):
        stream = BytesIO()
        v = (.5, -.25, .3)
        send(stream, 255, v)
        raw = stream.getvalue()
        self.assertEqual(decode(raw), (255, v))
        rx = Receiver()
        self.assertEqual(rx.feed(b"noise" + raw[:4], 0), STOP)
        self.assertEqual(rx.feed(raw[4:], .02), v)
        self.assertEqual(rx.feed(encode(0, *STOP) + raw, .03), STOP)
        self.assertEqual(rx.feed(encode(1, *v), .04), v)
        corrupt = raw[:-1] + bytes([raw[-1] ^ 1])
        self.assertEqual(rx.feed(corrupt, .05), STOP)
        self.assertEqual(rx.feed(encode(2, *v), .1), v)
        self.assertEqual(rx.read(.31), STOP)
        with self.assertRaises(ValueError):
            decode(corrupt)

    def test_image_to_control(self):
        import cv2
        cv2.setNumThreads(1)
        game = Match(visual=True)
        observed = game.observe()
        self.assertEqual(len(observed), 32)
        for p in game.pieces:
            self.assertTrue(any(q["team"] == p["team"] and q["score"] == p["score"]
                                and dist((q["x"], q["y"]), (p["x"], p["y"])) < 2
                                for q in observed))
        game.step()
        self.assertTrue(all(cmd != STOP for cmd in game.commands.values()))
        frame, labels, _ = synthetic_frame(game.pieces)
        self.assertEqual(len(labels), 32)
        detections = find_pieces(frame)
        self.assertTrue(detections)
        self.assertTrue(all(d["score"] is None for d in detections))

    def test_calibration_and_tracking(self):
        points = [[0, 0], [100, 0], [100, 100], [0, 100]]
        h, err = calibrate(points, [[0, 0], [200, 0], [200, -200], [0, -200]])
        self.assertLess(err, .001)
        self.assertAlmostEqual(pixel_to_robot(75, 50, h)[1], -100)
        with self.assertRaises(ValueError):
            calibrate([[0, 0]] * 4, points)
        tracker = Tracker()
        p = dict(team="red", score=5, x=50, y=10)
        track = tracker.update([p])[0]["id"]
        self.assertEqual(tracker.update([dict(p, x=52)])[0]["id"], track)
        self.assertEqual(tracker.update([]), [])

    def test_two_cameras_released_on_fault(self):
        from vision.camera import read_frames, streams
        front, rear = MagicMock(), MagicMock()
        rear.grab.return_value = False
        with patch("vision.camera.cv2.VideoCapture", side_effect=[front, rear]):
            with self.assertRaises(RuntimeError):
                with streams() as devices:
                    read_frames(devices)
        front.release.assert_called_once()
        rear.release.assert_called_once()
