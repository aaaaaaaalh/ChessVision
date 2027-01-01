import unittest, json, random, math
from itertools import combinations
from engine import (
    Match,
    Config,
    V,
    layout,
    inside,
    adapt,
    replace,
    camera,
    Command,
    Bot,
    Frame,
)


class Tests(unittest.TestCase):
    def test_layout(self):
        for seed in range(50):
            ds = layout(seed)
            self.assertEqual(ds, layout(seed))
            self.assertTrue(
                all((a.p - b.p).length >= 67 for a, b in combinations(ds, 2))
            )
            for t in (0, 1):
                self.assertEqual(sum(d.value for d in ds if d.team == t), 45)

    def test_score(self):
        d = replace(layout(1)[0], p=V(-1300, 0))
        self.assertTrue(inside(d, 0))
        for f in [
            dict(p=V(-1133.5, 0)),
            dict(p=V(-1300, 266.5)),
            dict(team=1),
            dict(grounded=False),
            dict(frame="body_mm"),
        ]:
            self.assertFalse(inside(replace(d, **f), 0))

    def test_adapter(self):
        r = dict(u=2, v=3, class_id=5, confidence=0.7)

        def dot(p=None):
            return adapt([r], 0, "front", {}, p).dots[0]

        self.assertEqual(dot().frame, "pixel")
        r.update(x=100, y=0)
        self.assertEqual(dot().frame, "body_mm")
        self.assertAlmostEqual(dot(((10, 20), math.pi / 2)).p.y, 120)

    def test_camera(self):
        ds = [
            replace(d, p=V(*p))
            for d, p in zip(
                layout(1), [(100, 0), (200, 0), (-100, 0), (0, 100), (2000, 200)]
            )
        ]
        f = camera(0, (V(0, 0), 0), ds, Config(noise=0, miss=0), random.Random(2))
        self.assertEqual([d.source for d in f.dots], ["front", "rear"])

    def test_timeout(self):
        m = Match(golden=True, c=Config(miss=1))
        m.paused = True
        m.step()
        self.assertEqual(m.now, 0)
        m.paused = False
        for _ in range(605):
            m.step()
        self.assertTrue(m.done)
        self.assertEqual(m.now, 60)
        self.assertFalse(m.bots[0].memory)

    def test_push(self):
        m = Match(modes=("manual", "manual"), c=Config(starts=((-600, 0), (450, 850))))
        m.cars[0].angle = math.pi
        m.bodies[0].position = (-750, 0)
        for _ in range(15):
            m.step(Command(400))
        self.assertTrue(inside(m.pieces[0], 0))
        m.bodies[0].position = (-700, 0)
        m.step()
        self.assertEqual(m.score[0], 0)

    def test_golden(self):
        m = Match(golden=True)
        m.bodies[0].position = (-1300, 0)
        m.step()
        self.assertTrue(m.done)

    def test_jam(self):
        bot = Bot(0, "auto", 1)
        bot.anchor = (0, V(0, 0))
        bot.last = Command(500)
        bot.decide(2, (V(0, 0), 0), Frame(2, []), Config())
        self.assertEqual(bot.jams, 1)

    def test_repeat(self):
        def play():
            m = Match()
            while not m.done:
                m.step()
            s = m.snapshot()
            del s["ms"]
            return json.dumps(s)

        self.assertEqual(play(), play())
