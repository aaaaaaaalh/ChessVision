"""Run from repository root. Legacy module is extracted from the audited commit."""

import csv, math, sys, subprocess, os
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

root = Path(__file__).resolve().parent
out = root / "v011"
cache = root / "__pycache__"
sys.path.insert(0, str(cache))


def run(job):
    import legacy, engine

    version, kind, mode, seed, t = job
    e = legacy if version == "old" else engine
    c = e.Config(**({"noise": 12, "miss": 0.18, "delay": 2} if kind == "noise" else {}))
    modes = ["auto", mode]
    if version == "short":
        c = e.replace(c, window=1.4, lock_limit=7, cooldown=3)
    elif version == "long":
        c = e.replace(c, window=3.5, lock_limit=16, cooldown=7)
    m = e.Match(seed, modes[::-1] if t else modes, c=c)
    if mode != "auto":
        m.bots[1 - t] = legacy.Bot(1 - t, mode, seed + 1 - t)
    index = 16 * t
    if kind in ("corner", "open"):
        b = m.bodies[index]
        b.position = (
            (1 if seed % 2 else -1) * (1466 if seed < 4 else 1390),
            (1 if seed % 4 < 2 else -1) * (966 if seed < 4 else 890),
        )
        if kind == "open":
            b.position = (
                (1 if seed % 2 else -1) * 1240,
                (1 if seed % 4 < 2 else -1) * 740,
            )
        m.pieces[index] = e.replace(m.pieces[index], p=b.position)
    bot = m.bots[t]
    car = m.cars[t]
    g = e.goal(t)
    hist = deque(maxlen=21)
    spin = idle = switch = success = 0
    last = None
    events = []
    prev = 0
    peak = lock = 0
    while not m.done:
        m.step()
        i = bot.target
        if bot.jams > prev:
            events.append((m.tick, m.score[t]))
            prev = bot.jams
        for tick, score in events[:]:
            if m.tick - tick > 100:
                events.remove((tick, score))
            elif m.score[t] > score:
                success += 1
                events.remove((tick, score))
        if i is not None and last != i:
            switch += int(last is not None)
            last = i
        if i is None or (hist and hist[-1][0] != i):
            hist.clear()
            lock = 0
        if i is None:
            continue
        lock += 1
        peak = max(peak, lock)
        hist.append((i, car.position, car.angle, (m.bodies[i].position - g).length))
        if len(hist) == 21:
            if hist[0][3] - hist[-1][3] < 25:
                idle += 1
            if (hist[0][1] - car.position).length < 40 and sum(
                abs(a[2] - b[2]) for a, b in zip(hist, list(hist)[1:])
            ) > math.pi:
                spin += 1
    a, b = m.score[t], m.score[1 - t]
    return dict(
        version=version,
        kind=kind,
        mode=mode,
        seed=seed,
        side=t,
        points=a,
        against=b,
        win=int(a > b),
        draw=int(a == b),
        spin=spin / 10,
        idle=idle / 10,
        maxlock=peak / 10,
        jams=bot.jams,
        recovered=success,
        switch=switch,
        corner=int(e.inside(m.pieces[index], t)) if kind in ("corner", "open") else "",
        ms=m.ms / 2400,
        hits=m.hits,
    )


if __name__ == "__main__":
    cache.mkdir(exist_ok=True)
    (cache / "legacy.py").write_bytes(
        subprocess.check_output(
            [
                "git",
                "-c",
                "safe.directory=" + root.parent.as_posix(),
                "show",
                "a01585f:decision_engine/engine.py",
            ],
            cwd=root.parent,
        )
    )
    version = sys.argv[1]
    assert version in ("old", "new", "tuning")
    jobs = [
        (version, k, o, s, t)
        for k, n in [("normal", 12), ("noise", 5), ("corner", 8)]
        for o in ["random", "near", "value", "rate", "auto"]
        for s in range(n)
        for t in range(2)
    ]
    if "open" in sys.argv:
        jobs = [
            (version, "open", o, s, t)
            for o in ["random", "near", "value", "rate", "auto"]
            for s in range(4)
            for t in range(2)
        ]
        version += "_open"
    elif version == "tuning":
        jobs = [
            (v, "normal", "random", s, t)
            for v in ("short", "new", "long")
            for s in range(12)
            for t in range(2)
        ]
    with ProcessPoolExecutor(8) as pool:
        rows = list(pool.map(run, jobs))
    with (out / (version + ".csv")).open("w", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)
