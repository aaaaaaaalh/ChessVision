import random, math, time
from dataclasses import dataclass, replace
import pymunk as pm
from pymunk import Vec2d as V

if __package__:
    from .planner import Monitor, plan, fits, clear
else:
    from planner import Monitor, plan, fits, clear


@dataclass(frozen=True)
class Config:
    radius: int = 88
    blade: int = 164
    speed: int = 700
    weight: float = 0.65
    turn: float = 4
    damping: float = 0.012
    fov: int = 128
    reach: int = 1800
    miss: float = 0.08
    noise: float = 4
    delay: int = 1
    ideal: bool = False
    window: float = 2.2
    lock_limit: float = 11
    cooldown: float = 5
    retries: int = 2
    reverse: float = 0.5
    blocked: float = 1.3
    reconsider: float = 0.35
    alternate_time: float = 1
    piece_ttl: float = 2
    opponent_ttl: float = 0.5
    starts: tuple = ((-450, -850), (450, 850))


@dataclass(frozen=True)
class Dot:
    id: int | None
    team: int | None
    name: str
    value: int | None
    p: V
    source: str
    confidence: float
    frame: str = "field_mm"
    grounded: bool = True


@dataclass
class Frame:
    stamp: float
    dots: list


@dataclass
class Command:
    speed: float = 0
    turn: float = 0


def adapt(rows, stamp, source, labels, pose=None):
    out = []
    for r in rows:
        t, n, v = labels.get(r["class_id"], (None, "?", None))
        p = V(r["u"], r["v"])
        f = "pixel"
        if "x" in r and "y" in r:
            p = V(r["x"], r["y"])
            f = "body_mm"
            if pose is not None:
                p = V(*pose[0]) + p.rotated(pose[1])
                f = "field_mm"
        out.append(Dot(r.get("id"), t, n, v, p, source, r["confidence"], f))
    return Frame(stamp, out)


def goal(t):
    return V(1300 if t else -1300, 0)


def inside(d, t):
    return (
        d.frame == "field_mm"
        and d.grounded
        and d.team == t
        and abs(d.p.x - goal(t).x) < 166.5
        and abs(d.p.y) < 266.5
    )


def layout(seed):
    rng = random.Random(seed)
    cells = rng.sample(
        [(x, y) for x in range(-245, 246, 70) for y in range(-245, 246, 70)], 32
    )
    return [
        Dot(
            i,
            i // 16,
            ("帅车车马马炮炮相相仕仕兵兵兵兵兵", "将车车马马炮炮象象士士卒卒卒卒卒")[
                i // 16
            ][i % 16],
            ([10, 5, 5] + [3] * 4 + [2] * 4 + [1] * 5)[i % 16],
            V(*p),
            "sim",
            1,
        )
        for i, p in enumerate(cells)
    ]


def camera(now, pose, objects, c, rng):
    p, a = pose
    if c.ideal:
        return Frame(now, objects)
    axis = V(1, 0).rotated(a)
    seen = []
    blockers = []
    for d in sorted(objects, key=lambda d: (d.p - p).length):
        v = d.p - p
        l = v.length
        x = v.dot(axis)
        if l > c.reach or abs(x) < l * math.cos(math.radians(c.fov / 2)):
            continue
        u = v.normalized()
        hidden = any(abs(u.cross(w)) < r and u.dot(w) > 0 for w, r in blockers)
        blockers.append((v, c.radius if d.id < 0 else 33.5))
        if not hidden and rng.random() >= c.miss:
            seen.append(
                replace(
                    d,
                    p=d.p + V(rng.gauss(0, c.noise), rng.gauss(0, c.noise)),
                    source="front" if x >= 0 else "rear",
                    confidence=1 - c.miss,
                )
            )
    return Frame(now, seen)


def limit(x, m):
    return max(-m, min(m, x))


class Bot:
    def __init__(self, t, mode, seed):
        self.t = t
        self.mode = mode
        self.rng = random.Random(seed)
        self.memory = {}
        self.target = None
        self.state = "扫描"
        self.path = []
        self.jams = 0
        self.anchor = None
        self.retry = 0
        self.ban = {}
        self.last = Command()
        self.mon = Monitor()

    def recover(self, now, p, a, c, why):
        m = self.mon
        self.jams += 1
        m.reason = why
        m.tries += 1
        m.reset(now, p, a)
        self.anchor = None
        if self.target is None or m.tries > c.retries or why == "锁定超时":
            if self.target is not None:
                self.ban[self.target] = now + c.cooldown
            self.target = None
            m.id = None
            self.state = "冷却换棋"
        elif m.tries == 1:
            self.state = "重选推角"
            self.retry = now + c.reconsider
        else:
            self.state = "退出重试"
            self.retry = now + c.reverse
        return Command()

    def decide(self, now, pose, frame, c):
        p, a = pose
        self.path = []
        for d in frame.dots:
            if d.frame == "field_mm" and d.id is not None:
                self.memory[d.id] = (frame.stamp, d)
        self.memory = {
            i: q
            for i, q in self.memory.items()
            if now - q[0] < (c.opponent_ttl if i < 0 else c.piece_ttl)
        }
        if now < self.retry:
            if self.state == "退出重试":
                u = V(1, 0).rotated(a)
                q = p - u * 38
                if fits(q, u, c) and clear(
                    q,
                    u,
                    c,
                    [
                        (x.p, c.radius + 35 if i < 0 else 33.5)
                        for i, (_, x) in self.memory.items()
                        if (x.p - p).dot(u) < 0
                    ],
                ):
                    return Command(-200, 0)
            return Command()
        if (
            not self.anchor
            or (p - self.anchor[1]).length > 45
            or abs(self.last.speed) < 100
        ):
            self.anchor = (now, p)
        if now - self.anchor[0] > c.blocked:
            return self.recover(now, p, a, c, "驱动受阻")
        opts = {
            i: d
            for i, (_, d) in self.memory.items()
            if i >= 0
            and d.team == self.t
            and not inside(d, self.t)
            and self.ban.get(i, 0) <= now
        }
        g = goal(self.t)

        def cost(i):
            d = opts[i]
            l = (d.p - p).length
            v = d.value or 1
            return {
                "random": self.rng.random(),
                "near": l,
                "value": l - 4000 * v,
                "rate": (l + (g - d.p).length) / v,
                "auto": (
                    (d.p + (d.p - g).normalized() * 200 - p).length * 2
                    + (g - d.p).length
                )
                / v**c.weight,
            }[self.mode]

        if self.target not in opts:
            self.target = min(opts, key=cost, default=None)
            self.mon.begin(self.target, now, p, a)
            self.anchor = None
        if self.target is None:
            self.state = "扫描"
            return Command(0, 1.7)
        d = opts[self.target]
        m = self.mon
        choice, m.marks = plan(d, g, c, self.memory, m.tries, m.preferred)
        if not choice:
            return self.recover(now, p, a, c, "推位不可达")
        dest, track, u = choice
        if not m.tries:
            m.preferred = u
        elif now - m.time > c.alternate_time:
            m.preferred = None
        v = track - p
        gap = c.radius + 45
        if v.dot(u) > 0 and abs(v.cross(u)) < min(
            42 if self.state == "向球门推棋" else 35, v.length * 0.22
        ):
            self.state = "向球门推棋"
            dest = track + u * 180
        elif v.dot(u) < gap and abs(v.cross(u)) < gap:
            self.state = "绕至侧面"
            dest = (
                d.p
                + u.perpendicular() * (gap + 85) * (1 if u.cross(p - d.p) >= 0 else -1)
                - u * max(-gap, v.dot(u))
            )
        else:
            self.state = "对准推点"
        if -1 in self.memory:
            w = self.memory[-1][1].p - p
            if (
                w.length < 330
                and w.dot(dest - p) > 0
                and abs(w.cross((dest - p).normalized())) < 210
            ):
                self.state = "避让对手"
                dest = p + w.perpendicular().normalized() * 320 - w * 0.45
        if self.state in ("绕至侧面", "避让对手"):
            margin = math.hypot(c.radius, c.blade / 2) + 6
            if abs(dest.x) > 1500 - margin or abs(dest.y) > 1000 - margin:
                dest = choice[0]
                if self.state == "避让对手":
                    return self.recover(now, p, a, c, "避让空间不足")
        self.path = [dest, d.p, g]
        near = (dest - p).length < 24
        angle = math.remainder((u.angle if near else (dest - p).angle) - a, math.tau)
        why = m.check(now, p, a, (choice[0] - p).length, angle, (g - d.p).length, c)
        if why:
            return self.recover(now, p, a, c, why)
        return Command(
            (0 if near else min(c.speed, (dest - p).length * 6))
            * max(0, math.cos(angle)) ** 4,
            0 if abs(angle) < 0.035 else angle * 5,
        )


class Match:
    def __init__(self, seed=42, modes=("auto", "rate"), golden=False, c=Config()):
        self.c = c
        self.seed = seed
        self.golden = golden
        self.tick = 0
        self.paused = False
        self.done = False
        self.space = s = pm.Space()
        s.damping = c.damping
        corners = [(-1500, -1000), (1500, -1000), (1500, 1000), (-1500, 1000)]
        for i, x in enumerate(corners):
            s.add(pm.Segment(s.static_body, corners[i - 1], x, 0))
        self.pieces = layout(seed)
        self.bodies = []
        self.cars = []
        self.queues = [[], []]
        for d in self.pieces:
            b = pm.Body(1, 560)
            b.position = d.p
            shape = pm.Circle(b, 33.5)
            shape.friction = 0.4
            s.add(b, shape)
            self.bodies.append(b)
        self.bots = []
        self.rng = []
        for t, m in enumerate(modes):
            b = pm.Body(18, 90000)
            b.position = c.starts[t]
            b.angle = (-b.position).angle
            r = c.radius
            h = c.blade / 2
            blade = pm.Segment(b, (r, -h), (r, h), 6)
            body = pm.Circle(b, r)
            for shape in (blade, body):
                shape.collision_type = t + 1
                shape.friction = 0.6
            s.add(b, blade, body)
            self.cars.append(b)
            self.bots.append(Bot(t, m, seed + t))
            self.rng.append(random.Random(seed * 10 + t))
        self.hits = 0
        self.first = [None, None]
        self.ms = 0
        self.score = [0, 0]
        s.add_collision_handler(1, 2).begin = self.contact

    def contact(self, *args):
        self.hits += 1
        return True

    @property
    def now(self):
        return self.tick / 10

    def step(self, manual=Command()):
        if self.paused or self.done:
            return
        for t, bot in enumerate(self.bots):
            b = self.cars[t]
            pose = (b.position, b.angle)
            q = self.queues[t]
            q.append(
                camera(
                    self.now,
                    pose,
                    self.pieces
                    + [Dot(-1, 1 - t, "车体", 0, self.cars[1 - t].position, "sim", 1)],
                    self.c,
                    self.rng[t],
                )
            )
            f = (
                q.pop(0)
                if self.c.ideal or len(q) > self.c.delay
                else Frame(self.now, [])
            )
            start = time.perf_counter()
            if bot.mode == "manual":
                bot.last = manual
                bot.state = "手动"
            else:
                bot.last = bot.decide(self.now, pose, f, self.c)
            if hasattr(bot, "mon") and bot.mon.phase != bot.state:
                bot.mon.phase = bot.state
                bot.mon.since = self.now
            self.ms += (time.perf_counter() - start) * 1000
        for _ in range(6):
            for b, bot in zip(self.cars, self.bots):
                b.velocity = b.rotation_vector * limit(bot.last.speed, self.c.speed)
                b.angular_velocity = limit(bot.last.turn, self.c.turn)
            self.space.step(1 / 60)
        self.tick += 1
        self.pieces = [
            replace(d, p=b.position) for d, b in zip(self.pieces, self.bodies)
        ]
        self.score = [
            sum(d.value for d in self.pieces if inside(d, t)) for t in range(2)
        ]
        for t, n in enumerate(self.score):
            if n and self.first[t] is None:
                self.first[t] = self.now
        self.done = self.now >= (60 if self.golden else 120) or (
            self.golden and any(self.score)
        )

    def snapshot(self):
        return dict(
            time=self.now,
            score=self.score,
            hits=self.hits,
            first=self.first.copy(),
            ms=self.ms / max(1, self.tick * 2),
            pieces=[[d.name, d.team, *d.p] for d in self.pieces],
            cars=[
                [
                    *b.position,
                    b.angle,
                    bot.mode,
                    bot.state,
                    bot.target,
                    bot.path,
                    bot.jams,
                ]
                for b, bot in zip(self.cars, self.bots)
            ],
            radius=self.c.radius,
            blade=self.c.blade,
            done=self.done,
            diagnostics=[b.mon.report(b, self.now) for b in self.bots],
        )
