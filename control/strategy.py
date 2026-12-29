"""Baseline policy for simulated observations."""
from math import hypot, dist

from control.planning import behind, steer
from control.communication import STOP


RADIUS = 33.5
BOT = 110
CONTACT = BOT + RADIUS
GOALS = {"red": (-1300, 0), "white": (1300, 0)}


def inside(piece, team):
    """Strict inclusion: a tangent to the goal line does not count."""
    return (piece["team"] == team and abs(piece["x"] - GOALS[team][0]) < 200 - RADIUS
            and abs(piece["y"]) < 300 - RADIUS and not piece.get("stacked", False))


def select_target(pieces, team):
    """Choose the highest-scoring friendly piece, breaking ties by distance."""
    if team not in ("red", "white"):
        raise ValueError("Expected red or white")
    return max(
        (p for p in pieces if p["team"] == team),
        key=lambda p: (p["score"], -hypot(p["x"], p["y"])),
        default=None,
    )


class Controller:
    """Plan in field coordinates. Observations must carry stable integer IDs."""
    def __init__(self, team):
        self.goal = GOALS[team]
        self.team = team
        self.target = None
        self.state = "SEARCH"
        self.until = 0
        self.cooldown = {}

    def update(self, pos, pieces, opponent, now, remaining):
        if remaining <= 0 or not pieces:
            self.state, self.target, self.until = "STOP", None, 0
            return STOP
        self.cooldown = {k: t for k, t in self.cooldown.items() if t > now}
        if now < self.until:
            return self.escape
        candidates = {p["id"]: p for p in pieces if p["team"] == self.team
                      and p.get("score") in (1, 2, 3, 5, 10) and not p.get("stacked", False)
                      and not inside(p, self.team) and self.cooldown.get(p["id"], 0) <= now}
        if not candidates:
            self.state, self.target = "SEARCH", None
            return STOP
        if self.target not in candidates:
            def utility(p):
                xy = p["x"], p["y"]
                cost = 250 + dist(pos, xy) + dist(xy, self.goal)
                return (p["score"] if remaining > 6 else 1) / cost
            self.target = max(candidates.values(), key=utility)["id"]
            self.state, self.start, self.check = "ALIGN", now, (now, pos)
        piece = candidates[self.target]
        xy = piece["x"], piece["y"]
        last, previous = self.check
        if now - self.start > 9 or (now - last >= 1.2 and dist(previous, pos) < 45):
            self.cooldown[self.target] = now + 2
            self.target, self.state, self.until = None, "RECOVER", now + 0.4
            self.escape = steer(pos, (0, -600 if pos[1] >= 0 else 600), [], 0.32)
            return self.escape
        if now - last >= 1.2:
            self.check = now, pos
        goal = self.goal[0], max(-180, min(180, piece["y"]))
        stage, (ux, uy) = behind(xy, goal, CONTACT + 35)
        dx, dy = xy[0] - pos[0], xy[1] - pos[1]
        along, lateral = dx * ux + dy * uy, dy * ux - dx * uy
        obstacles = [(*opponent, 2 * BOT + 10)] if opponent else []
        if self.state == "PUSH" and (along < 0 or along > 300 or abs(lateral) > 50):
            self.state = "ALIGN"
        if self.state == "ALIGN":
            if along > CONTACT - 8 and abs(lateral) < 14:
                self.state = "PUSH"
            else:
                return steer(pos, stage, [(*xy, CONTACT + 4), *obstacles], 0.65)
        # Drive through the target, correcting cross-track error before contact.
        correction = max(-0.5, min(0.5, lateral / 45))
        aim = xy[0] + 180 * (ux - uy * correction), xy[1] + 180 * (uy + ux * correction)
        return steer(pos, aim, obstacles, 0.48)
