import csv
from pathlib import Path

root = Path(__file__).parent / "v011"


def load(v):
    with (root / (v + ".csv")).open() as f:
        return list(csv.DictReader(f))


def stats(rows):
    def total(k):
        return sum(float(x[k] or 0) for x in rows)

    return [
        len(rows),
        *[
            round(total(k) / len(rows), 4)
            for k in [
                "points",
                "against",
                "win",
                "spin",
                "idle",
                "maxlock",
                "switch",
                "ms",
                "hits",
            ]
        ],
        *[int(total(k)) for k in ["win", "draw", "jams", "recovered", "corner"]],
    ]


old, new = load("old"), load("new")
for kind in ["all", "normal", "noise", "corner", "open"]:
    a, b = (
        (load("old_open"), load("new_open"))
        if kind == "open"
        else (
            [x for x in rows if kind == "all" or x["kind"] == kind]
            for rows in [old, new]
        )
    )
    assert [[x[k] for k in ("kind", "mode", "seed", "side")] for x in a] == [
        [x[k] for k in ("kind", "mode", "seed", "side")] for x in b
    ]
    print(kind, stats(a), stats(b))
svg = [
    '<svg xmlns="http://www.w3.org/2000/svg" width="820" height="550" font-family="Microsoft YaHei,sans-serif" font-size="17"><rect width="100%" height="100%" fill="#f4f8fa"/><text x="30" y="40">500 场配对实验　每版 250 场均值　　灰 v0.1.0　绿 v0.1.1</text>'
]
for i, (name, k) in enumerate(
    [
        ("目标内原地旋转 / 秒", 4),
        ("无推进锁定 / 秒", 5),
        ("单场最长锁定 / 秒", 6),
        ("终场得分", 1),
        ("胜率 / %", 3),
        ("两车决策均值 / ms", 8),
    ]
):
    y = 85 + i * 77
    values = [stats(r)[k] * (100 if k == 3 else 1) for r in [old, new]]
    svg.append(f'<text x="30" y="{y+15}">{name}</text>')
    for j, v in enumerate(values):
        w = 460 * v / max(values)
        color = ["#8595ac", "#008272"][j]
        svg.append(
            f'<rect x="225" y="{y-14+j*25}" width="{w}" height="19" fill="{color}"/><text x="{235+w}" y="{y+2+j*25}">{v:.4g}</text>'
        )
(root / "comparison.svg").write_text("\n".join(svg + ["</svg>"]), encoding="utf8")
