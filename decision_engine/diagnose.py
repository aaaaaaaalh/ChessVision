from pathlib import Path
from collections import Counter
import math, json, hashlib

root = Path(__file__).parent
out = root / "v011"
out.mkdir(exist_ok=True)
raw = (root.parent / "match.json").read_bytes()
f = json.loads(raw)
assert len(f) == 1077
(out / "clip.json").write_text(
    json.dumps(f[278:], separators=(",", ":")), encoding="utf8"
)
lines = [
    hashlib.sha256(raw).hexdigest(),
    str(f[300]["cars"][0]),
    str(f[300]["pieces"][1]),
    str(set(tuple(x["score"]) for x in f[284:])),
]
for i, j in [(278, 749), (450, 550), (750, 1076)]:
    a = [x["cars"][0] for x in f[i : j + 1]]
    pairs = list(zip(a, a[1:]))
    lines.append(
        str(
            (
                i,
                j,
                Counter(x[5] for x in a),
                Counter(x[4] for x in a),
                sum(x[4] != y[4] for x, y in pairs),
                sum(abs(y[2] - x[2]) for x, y in pairs) / math.tau,
                sum(math.dist(x[:2], y[:2]) for x, y in pairs),
                math.dist(a[0][:2], a[-1][:2]),
                sum(math.dist(x[:2], x[6][0]) < 15 for x in a),
                a[-1][7],
            )
        )
    )
(out / "trace.txt").write_text("\n".join(lines), encoding="utf8")
