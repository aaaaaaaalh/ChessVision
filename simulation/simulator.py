"""Low-cost fixed-step planar match. All distances in mm, time in seconds."""
from dataclasses import dataclass
from math import hypot

from control.communication import Receiver, encode, mock_send, STOP
from control.motion import chassis_velocity, limited_wheels
from control.strategy import BOT, CONTACT, Controller, GOALS, RADIUS, inside
from simulation.generator import generate_pieces, synthetic_frame

DT = 0.05
GEOMETRY = dict(radius=0.04, half_length=0.08, half_width=0.09)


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


def clamp(x, y, radius):
    return (max(-1500 + radius, min(1500 - radius, x)),
            max(-1000 + radius, min(1000 - radius, y)))


def resolve(robots, pieces):
    """Quasi-static contacts. Sweeping on x avoids checking every disc pair."""
    if len(robots) == 2:
        a, b = robots
        dx, dy = a.x - b.x, a.y - b.y
        d = hypot(dx, dy)
        if d < 2 * BOT:
            ux, uy = (dx / d, dy / d) if d else (1, 0)
            gap = BOT - d / 2
            a.x, a.y = clamp(a.x + ux*gap, a.y + uy*gap, BOT)
            b.x, b.y = clamp(b.x - ux*gap, b.y - uy*gap, BOT)
    for robot in robots:
        robot.x, robot.y = clamp(robot.x, robot.y, BOT)
        for p in pieces:
            dx, dy = p["x"] - robot.x, p["y"] - robot.y
            if abs(dx) >= CONTACT or abs(dy) >= CONTACT:
                continue
            d = hypot(dx, dy)
            if d < CONTACT:
                ux, uy = (dx / d, dy / d) if d else (1, 0)
                p["x"], p["y"] = clamp(robot.x + CONTACT*ux, robot.y + CONTACT*uy, RADIUS)
    ordered = sorted(pieces, key=lambda p: p["x"])
    for i, a in enumerate(ordered):
        for j in range(i + 1, len(ordered)):
            b = ordered[j]
            dx = b["x"] - a["x"]
            if dx >= 2 * RADIUS:
                break
            dy = b["y"] - a["y"]
            d = hypot(dx, dy)
            if d < 2 * RADIUS:
                ux, uy = (dx / d, dy / d) if d else (1, 0)
                gap = RADIUS - d / 2
                a["x"], a["y"] = clamp(a["x"] - gap*ux, a["y"] - gap*uy, RADIUS)
                b["x"], b["y"] = clamp(b["x"] + gap*ux, b["y"] + gap*uy, RADIUS)


class Match:
    def __init__(self, seed=42, team="both", golden=False, visual=False):
        self.pieces = generate_pieces(seed)
        self.duration = 60 if golden else 120
        self.golden = golden
        self.tick = 0
        self.done = False
        self.visual = visual
        self.robots = {t: Robot(-450, -850) if t == "red" else Robot(450, 850)
                       for t in GOALS if team in (t, "both")}
        if not self.robots:
            raise ValueError("Unknown team")
        self.bots = {t: Controller(t) for t in self.robots}
        self.receivers = {t: Receiver() for t in self.robots}
        self.commands = dict.fromkeys(self.robots, STOP)
        self.observed = []
        if visual:
            from vision.detector import Tracker
            self.tracker = Tracker()

    @property
    def elapsed(self):
        return self.tick * DT

    def scores(self):
        return {t: sum(p["score"] for p in self.pieces if inside(p, t)) for t in GOALS}

    def stop(self):
        self.done = True
        for team, bot in self.bots.items():
            bot.state = "STOP"
            self.commands[team] = self.receivers[team].feed(encode(self.tick, *STOP), self.elapsed)

    def observe(self):
        if not self.visual:
            return self.pieces
        if self.tick % 2 == 0:
            from vision.detector import find_pieces
            image, _, matrix = synthetic_frame(self.pieces)
            self.observed = self.tracker.update(find_pieces(image, matrix, digits=True))
        return self.observed

    def step(self):
        if self.done:
            return
        pieces = self.observe()
        positions = {t: (r.x, r.y) for t, r in self.robots.items()}
        for team, robot in self.robots.items():
            other = positions.get("white" if team == "red" else "red")
            v = self.bots[team].update(positions[team], pieces, other, self.elapsed,
                                       self.duration - self.elapsed)
            wheels = limited_wheels(*v, limit=22., **GEOMETRY)
            packet = encode(self.tick, *chassis_velocity(wheels, **GEOMETRY))
            command = self.receivers[team].feed(packet, self.elapsed)
            self.commands[team] = command
            robot.step(mock_send(*command), DT)
        for _ in range(2):
            resolve(list(self.robots.values()), self.pieces)
        self.tick += 1
        if self.elapsed >= self.duration or (self.golden and any(self.scores().values())):
            self.stop()

    def render(self, paused=False):
        """Render a single frame only when requested. No files written."""
        import cv2
        import numpy as np

        img = np.full((700, 960, 3), (38, 31, 25), np.uint8)
        ink = (232, 239, 244)
        colors = {"red": (61, 83, 251), "white": (247, 239, 225)}
        font = cv2.FONT_HERSHEY_SIMPLEX

        def xy(x, y):
            return round(480 + 0.3*x), round(360 - 0.3*y)

        def text(s, pos, color=ink, size=0.5):
            cv2.putText(img, s, pos, font, size, color, 1, cv2.LINE_AA)

        cv2.rectangle(img, (30, 60), (930, 660), (86, 96, 61), -1)
        cv2.rectangle(img, (30, 60), (930, 660), ink, 2)
        cv2.rectangle(img, xy(-300, 300), xy(300, -300), (143, 155, 122), 1)
        cv2.line(img, (480, 60), (480, 660), (143, 155, 122))
        scores = self.scores()
        for cx, cy in [(-450, -850), (450, 850)]:
            cv2.rectangle(img, xy(cx-150, cy+150), xy(cx+150, cy-150), (143, 155, 122))
        for t, (gx, _) in GOALS.items():
            cv2.rectangle(img, xy(gx-200, 300), xy(gx+200, -300), colors[t], 2)
            text(f"{t.upper()}   {scores[t]:02}", (34 if gx < 0 else 787, 38), colors[t], 0.8)
        title = "FINAL" if self.done else "PAUSED" if paused else "GOLDEN" if self.golden else "MATCH"
        text(f"{title}   {self.duration-self.elapsed:05.1f} s", (360, 38), size=0.72)
        for p in self.pieces:
            u, v = xy(p["x"], p["y"])
            cv2.circle(img, (u, v), 10, (18, 19, 18), -1, cv2.LINE_AA)
            text(str(p["score"]), (u - (7 if p["score"] == 10 else 4), v+4), colors[p["team"]], 0.36)
        for t, r in self.robots.items():
            u, v = xy(r.x, r.y)
            cv2.circle(img, (u, v), 33, colors[t], -1, cv2.LINE_AA)
            cv2.circle(img, (u, v), 28, (45, 44, 40), -1, cv2.LINE_AA)
            text(self.bots[t].state, (u-23, v+4), colors[t], 0.34)
            vx, vy, _ = self.commands[t]
            speed = hypot(vx, vy)
            if speed:
                start = (u + round(34*vx/speed), v + round(34*vy/speed))
                end = (start[0]+round(55*vx), start[1]+round(55*vy))
                cv2.arrowedLine(img, start, end, colors[t], 2, tipLength=.3)
            source = self.observed if self.visual else self.pieces
            target = next((p for p in source if p["id"] == self.bots[t].target), None)
            if target:
                cv2.circle(img, xy(target["x"], target["y"]), 13, colors[t], 1, cv2.LINE_AA)
        source = "IMAGE" if self.visual else "IDEAL"
        text(f"CHESSVISION    /    {source}                          SPACE   pause       R   restart       Q   exit",
             (34, 686))
        return img
