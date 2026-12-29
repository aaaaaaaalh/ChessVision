"""Generate repeatable synthetic piece coordinates for integration tests."""
from random import Random


def generate_pieces(seed=42):
    """32 pieces on a shuffled, jittered grid within the central 600 mm square."""
    rng = Random(seed)
    slots = [(x, y) for x in range(-250, 251, 100) for y in range(-250, 251, 100)]
    rng.shuffle(slots)
    pieces = []
    for team in ("red", "white"):
        for score, count in ((10, 1), (5, 2), (3, 4), (2, 4), (1, 5)):
            for _ in range(count):
                x, y = slots.pop()
                pieces.append(dict(team=team, score=score,
                                   x=x + rng.randint(-15, 15), y=y + rng.randint(-15, 15)))
    return pieces
