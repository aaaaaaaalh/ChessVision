from unittest import TestCase
from pathlib import Path
import json, math
from engine import (
    Bot,
    Frame,
    V,
    goal,
    Config,
    layout,
    replace,
    plan,
    fits,
    Monitor,
    Match,
    Command,
)


class Boundary(TestCase):
    def setUp(self):
        self.c = Config()
        self.d = layout(1)[0]

    def choice(self, p, others=()):
        return plan(
            replace(self.d, p=p),
            goal(0),
            self.c,
            {x.id: (0, x) for x in others},
            0,
            None,
        )[0]

    def test_walls(self):
        for p in [V(-1466, -505), V(1466, 400), V(100, 966), V(100, -966)]:
            with self.subTest(p=p):
                start, track, u = self.choice(p)
                self.assertTrue(fits(start, u, self.c))
                self.assertTrue(fits(track - u * 128, u, self.c))
                self.assertLessEqual((track - p).length, 82)

    def test_corners(self):
        for x in (-1466, 1466):
            for y in (-966, 966):
                self.assertIsNone(self.choice(V(x, y)))

    def test_goal_edge(self):
        self.assertIsNotNone(self.choice(V(-1133, 0)))

    def test_blade(self):
        self.assertFalse(fits(V(1411, 0), V(1, 0), self.c))

    def test_crowd(self):
        pieces = [replace(self.d, id=i + 1, p=V(70 * i, 0)) for i in range(1, 5)]
        self.assertTrue(self.choice(V(0, 0), pieces))

    def test_moving_opponent(self):
        opp = replace(self.d, id=-1, p=V(208, 0))
        for y in range(-40, 41, 20):
            choice = self.choice(V(0, 0), [replace(opp, p=V(208, y))])
            if choice:
                self.assertGreater((choice[0] - V(208, y)).length, 200)
        self.assertEqual(
            self.choice(V(0, 0), [replace(opp, p=V(900, 0))])[0], V(208, 0)
        )

    def test_spin(self):
        m = Monitor()
        p = V(0, 0)
        m.begin(0, 0, p, 0)
        for i in range(23):
            why = m.check(i / 10, p, i * 0.35, 100, 1, 500, self.c)
        self.assertEqual(why, "原地旋转")

    def test_turn_progress(self):
        m = Monitor()
        p = V(0, 0)
        m.begin(0, 0, p, 0)
        for i in range(23):
            self.assertFalse(
                m.check(i / 10, p, i * 0.1, 100, 2.2 - i * 0.1, 500, self.c)
            )

    def test_jitter(self):
        b = Bot(0, "auto", 1)
        for i in range(20):
            d = replace(self.d, p=V(0, (-1) ** i * 4))
            cmd = b.decide(
                i / 10, (V(208, 0), math.pi * 11), Frame(i / 10, [d]), self.c
            )
            self.assertLess(abs(cmd.turn), 0.2)

    def test_cooldown(self):
        b = Bot(0, "auto", 1)
        pose = (V(500, 0), 0)
        for i in range(16):
            b.decide(
                i / 10, pose, Frame(i / 10, [replace(self.d, p=V(1466, 966))]), self.c
            )
        self.assertIn(0, b.ban)
        for t, expected in [(2, None), (8, 0)]:
            b.decide(t, pose, Frame(t, [replace(self.d, p=V(0, 0))]), self.c)
            self.assertEqual(b.target, expected)

    def test_recorded_pose(self):
        f = json.loads((Path(__file__).parent / "v011/clip.json").read_text())[22]
        self.assertEqual(f["time"], 30)
        x, y, a, *_ = f["cars"][0]
        p = V(*f["pieces"][1][2:])
        start, track, u = self.choice(p)
        self.assertGreater((start - V(x, y)).length, 20)
        self.assertTrue(fits(start, u, self.c))

    def test_match_timeout(self):
        m = Match(3, ("auto", "manual"))
        for i in range(350):
            m.step(Command(100, 1))
            self.assertLessEqual(m.snapshot()["diagnostics"][0]["lock"], 12)
