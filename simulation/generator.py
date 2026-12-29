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
                pieces.append(dict(id=len(pieces), team=team, score=score,
                                   x=x + rng.randint(-15, 15), y=y + rng.randint(-15, 15)))
    return pieces


def synthetic_frame(pieces, scale=0.5):
    """In-memory tabletop camera for algorithm tests. Digits stand in for glyphs."""
    import cv2
    import numpy as np

    width, height = round(3000 * scale), round(2000 * scale)
    image = np.full((height, width, 3), (185, 207, 190), np.uint8)
    labels = []
    r = round(32 * scale)
    for p in pieces:
        u, v = round(width / 2 + scale * p["x"]), round(height / 2 - scale * p["y"])
        cv2.circle(image, (u, v), r, (20, 20, 20), -1)
        text = str(p["score"])
        color = (25, 30, 248) if p["team"] == "red" else (245, 245, 245)
        size = (0.88 if len(text) == 2 else 1.1) * scale
        (w, h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, size, 2)
        cv2.putText(image, text, (u - w // 2, v + h // 2), cv2.FONT_HERSHEY_SIMPLEX,
                    size, color, 2, cv2.LINE_AA)
        labels.append((p["team"], p["score"], u/width, v/height, 2*r/width, 2*r/height))
    matrix = [[1/scale, 0, -width/(2*scale)], [0, -1/scale, height/(2*scale)], [0, 0, 1]]
    return image, labels, matrix
