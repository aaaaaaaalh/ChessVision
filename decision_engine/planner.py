"""Local push planner. All obstacles come from the controller's observation memory."""

from pymunk import Vec2d as V
import math


def fits(p, u, c):
    r = c.radius
    if abs(p.x) > 1500 - r or abs(p.y) > 1000 - r:
        return False
    tip = p + u * r
    return (
        abs(tip.x) + abs(u.y) * c.blade / 2 <= 1494
        and abs(tip.y) + abs(u.x) * c.blade / 2 <= 994
    )


def clear(p, u, c, obstacles):
    for q, r in obstacles:
        v = q - p
        if v.length < c.radius + r - 2:
            return False
        if (
            math.hypot(v.dot(u) - c.radius, max(0, abs(v.cross(u)) - c.blade / 2))
            < r + 5
        ):
            return False
    return True


def plan(d, g, c, memory, attempt, preferred):
    axis = (g - d.p).normalized()
    obstacles = [
        (x.p, c.radius + 35 if i < 0 else 33.5)
        for i, (_, x) in memory.items()
        if i != d.id and (x.p - d.p).length < 500
    ]
    directions = [axis.rotated(math.radians(a)) for a in (0, 25, -25, 50, -50, 75, -75)]
    if (
        preferred is not None
        and not attempt
        and preferred.dot(axis) < 0.99
        and preferred.dot(axis) > 0.6
    ):
        directions.insert(1, preferred)
    if abs(d.p.x) > 1240:
        directions.append(V(0, 1 if g.y > d.p.y else -1))
    if abs(d.p.y) > 740:
        directions.append(V(1 if g.x > d.p.x else -1, 0))
    marks = []
    choice = None
    fallback = None
    hard = [x for x in obstacles if x[1] > 34]
    for u in directions:
        if attempt and preferred is not None and preferred.dot(u) > 0.96:
            continue
        n = u.perpendicular()
        offsets = [0]
        if abs(d.p.x) > 1240 or abs(d.p.y) > 740:
            offsets.extend([c.blade * 0.4, -c.blade * 0.4])
        valid = False
        for offset in offsets:
            track = d.p + n * offset
            start = track - u * (c.radius + 120)
            end = track - u * (c.radius + 40)
            future = d.p + u * 70
            if (
                abs(future.x) > 1467
                or abs(future.y) > 967
                or (future - g).length > (d.p - g).length + 10
            ):
                continue
            if not fits(start, u, c) or not fits(end + u * 70, u, c):
                continue
            if not all(clear(q, u, c, hard) for q in (start, (start + end) / 2, end)):
                continue
            if any((q - future).length < r + 32 for q, r in hard):
                continue
            # Loose pieces can be pushed together. Prefer an unobstructed lane.
            if any(
                (q - start).length < r + c.radius or (q - future).length < r + 32
                for q, r in obstacles
            ):
                if fallback is None:
                    fallback = (start, track, u)
                if axis.dot(u) > 0.99:
                    break
                continue
            valid = True
            break
        marks.append([round(start.x), round(start.y), valid])
        if fallback and axis.dot(u) > 0.99:
            break
        if valid:
            choice = (start, track, u)
            break
    if not choice and fallback:
        choice = fallback
        marks.append([round(choice[0].x), round(choice[0].y), "crowded"])
    return choice, marks


class Monitor:
    def __init__(self):
        self.id = None
        self.reason = "—"
        self.marks = []
        self.phase = ""
        self.since = 0
        self.progress = 0
        self.rotation = 0
        self.error = 0
        self.distance = 0
        self.tries = 0

    def begin(self, i, now, p, a):
        self.id = i
        self.start = now
        self.tries = 0
        self.preferred = None
        self.marks = []
        self.reset(now, p, a)

    def reset(self, now, p, a):
        self.time = now
        self.pos = p
        self.angle = a
        self.rotation = 0
        self.best = None
        self.progress = 0
        self.net = 0

    def check(self, now, p, a, distance, error, goal, c):
        self.rotation += abs(math.remainder(a - self.angle, math.tau))
        self.angle = a
        self.distance = distance
        self.error = abs(error)
        self.net = (p - self.pos).length
        if self.best is None:
            self.best = (distance, self.error, goal)
        l, e, g = self.best
        self.progress = g - goal
        if now - self.start >= c.lock_limit:
            return "锁定超时"
        if now - self.time < c.window:
            return ""
        if self.progress < 25:
            if self.rotation > math.pi and self.net < 55:
                return "原地旋转"
            if l - distance < 45 and e - self.error < 0.65:
                return "状态停滞" if now - self.since >= c.window else "绕行无进展"
        self.reset(now, p, a)
        return ""

    def report(self, bot, now):
        if self.phase != bot.state:
            self.phase = bot.state
            self.since = now
        return dict(
            lock=round(now - self.start, 1) if self.id == bot.target != None else 0,
            state=round(now - self.since, 1),
            points=self.marks if bot.target != None else [],
            reason=self.reason,
            progress=round(self.progress),
            turn=round(math.degrees(self.rotation)),
            error=round(math.degrees(self.error)),
            distance=round(self.distance),
            net=round(getattr(self, "net", 0)),
            tries=self.tries,
            cool={
                str(i): round(v - now, 1)
                for i, v in bot.ban.items()
                if i != None and v > now
            },
        )
