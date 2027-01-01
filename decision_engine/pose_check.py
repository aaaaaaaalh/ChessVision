"""Cold starts from recorded geometry. No velocities or controller history in replay."""

from pathlib import Path
import json, math
from engine import Match, replace

out = Path(__file__).parent / "v011"
frames = json.loads((out / "clip.json").read_text())
results = []
for sec in (30, 45, 75, 90):
    f = frames[sec * 10 - 278]
    m = Match(42, ("auto", "manual"))
    for b, row in zip(m.cars, f["cars"]):
        b.position = row[:2]
        b.angle = row[2]
    for i, row in enumerate(f["pieces"]):
        m.bodies[i].position = row[2:]
        m.pieces[i] = replace(m.pieces[i], p=m.bodies[i].position)
    b = m.cars[0]
    bot = m.bots[0]
    a = b.angle
    turn = 0
    peak = lock = 0
    prev = None
    for _ in range(200):
        m.step()
        turn += abs(b.angle - a)
        a = b.angle
        lock = lock + 1 if prev == bot.target != None else int(bot.target != None)
        prev = bot.target
        peak = max(peak, lock)
    results.append(
        dict(
            start=sec,
            turns=round(turn / math.tau, 2),
            max_lock=peak / 10,
            score=m.score,
            recovery=bot.jams,
        )
    )
print(results)
(out / "cold.json").write_text(json.dumps(results, indent=2))
