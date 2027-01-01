from engine import Match, Config
import json, csv, os

from concurrent.futures import ProcessPoolExecutor


def run(job):
    seed, side, opp, ideal = job
    modes = ["auto", opp]
    m = Match(seed, modes[::-1] if side else modes, c=Config(ideal=ideal))
    while not m.done:
        m.step()
    a, b = m.score[side], m.score[1 - side]
    return dict(
        seed=seed,
        side=side,
        opponent=opp,
        ideal=ideal,
        points=a,
        against=b,
        win=int(a > b),
        draw=int(a == b),
        first=m.first[side],
        other_first=m.first[1 - side],
        contacts=m.hits,
        jams=m.bots[side].jams,
        other_jams=m.bots[1 - side].jams,
        ms=m.ms / 2400,
    )


if __name__ == "__main__":
    os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "v011"))
    with ProcessPoolExecutor(8) as pool:
        rows = list(
            pool.map(
                run,
                [
                    (s, t, o, i)
                    for i in (False, True)
                    for o in ["random", "near", "value", "rate", "auto"]
                    for s in range(2 if i else 10)
                    for t in range(2)
                ],
            )
        )
    with open("results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)
    with open("results.json", "w") as f:
        json.dump(rows, f, indent=2)
