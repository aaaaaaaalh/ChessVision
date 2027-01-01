import sys, json, math
from pathlib import Path
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QComboBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QHBoxLayout,
    QSlider,
    QFileDialog,
    QCheckBox,
    QTextBrowser,
)
from PySide6.QtGui import QPainter, QColor, QPen, QFont
from PySide6.QtCore import Qt, QTimer, QRectF, QPointF
from engine import Config, Match, Command


class Board(QWidget):
    def paintEvent(self, event):
        s = self.parent().state
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        scale = min(self.width() / 3100, self.height() / 2100)
        p.translate(self.width() / 2, self.height() / 2)
        p.scale(scale, scale)
        p.fillRect(-1500, -1000, 3000, 2000, QColor("#114448"))
        p.setPen(QPen(QColor("#276064"), 3))
        for x in range(-1400, 1500, 200):
            p.drawLine(x, -1000, x, 1000)
        for y in range(-800, 900, 200):
            p.drawLine(-1500, y, 1500, y)
        p.setPen(QPen(QColor("#67a99f"), 5, Qt.DashLine))
        p.drawRect(-300, -300, 600, 600)
        colors = [QColor("#ff8070"), QColor("#edf6ff")]
        for t, (x, y, a, mode, status, target, path, jams) in enumerate(s["cars"]):
            for cx, cy, ok in s.get("diagnostics", [{}, {}])[t].get("points", []):
                p.setBrush(Qt.NoBrush)
                p.setPen(
                    QPen(
                        QColor(
                            "#ffd460"
                            if ok == "crowded"
                            else "#66ffbb" if ok else "#ff5353"
                        ),
                        6,
                    )
                )
                p.drawEllipse(QPointF(cx, -cy), 21, 21)
            color = colors[t]
            p.setPen(QPen(color, 6))
            p.drawRect(1100 if t else -1500, -300, 400, 600)
            p.drawRect(300 if t else -600, -1000 if t else 700, 300, 300)
            p.setPen(QPen(color, 6, Qt.DashLine))
            prev = QPointF(x, -y)
            for u, v in path:
                pt = QPointF(u, -v)
                p.drawLine(prev, pt)
                prev = pt
            p.save()
            p.translate(x, -y)
            p.rotate(-math.degrees(a))
            r = s["radius"]
            h = s["blade"] / 2
            p.setBrush(color)
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(), r, r)
            p.setPen(QPen(QColor("#102332"), 16))
            p.drawLine(-35, 0, 55, 0)
            p.setPen(QPen(QColor("#ffcd54"), 12))
            p.drawLine(QPointF(r, -h), QPointF(r, h))
            p.restore()
        p.setFont(QFont("Microsoft YaHei", 32, QFont.Bold))
        for i, (n, t, x, y) in enumerate(s["pieces"]):
            if s["cars"][t][5] == i:
                p.setPen(QPen(QColor("#ffcd54"), 8))
                p.drawEllipse(QPointF(x, -y), 48, 48)
            p.setBrush(colors[t])
            p.setPen(QColor("#102332"))
            p.drawEllipse(QPointF(x, -y), 33.5, 33.5)
            p.drawText(QRectF(x - 34, -y - 34, 68, 68), Qt.AlignCenter, n)
        p.end()


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("棋场  /  Decision Engine   0.1.1  ·  独立仿真")
        self.resize(1220, 770)
        box = QVBoxLayout(self)
        bar = QHBoxLayout()
        box.addLayout(bar)

        def add(w):
            bar.addWidget(w)
            return w

        def select(items):
            w = add(QComboBox())
            w.addItems(items)
            return w

        def spin(title, a, b, v):
            add(QLabel(title))
            w = add(QSpinBox())
            w.setRange(a, b)
            w.setValue(v)
            return w

        def button(title, fn):
            w = add(QPushButton(title))
            w.clicked.connect(fn)
            return w

        self.seed = spin("种子", 0, 99999, 42)
        self.modes = ["auto", "random", "near", "value", "rate", "manual"]
        names = ["自主", "随机", "最近", "高分", "效率"]
        add(QLabel("红"))
        self.red = select(names)
        add(QLabel("白"))
        self.white = select(names + ["手动"])
        self.white.setCurrentIndex(4)
        self.speed = spin("限速", 150, 900, 700)
        self.fov = spin("视角", 60, 180, 128)
        self.gold = add(QCheckBox("金球"))
        self.ideal = add(QCheckBox("理想"))
        button("应用并重开", self.reset)
        middle = QHBoxLayout()
        box.addLayout(middle, 1)
        self.board = Board(self)
        middle.addWidget(self.board, 1)
        self.info = QTextBrowser()
        self.info.setFixedWidth(280)
        middle.addWidget(self.info)
        bar = QHBoxLayout()
        box.addLayout(bar)
        self.play = button("启动", self.toggle)
        self.weight = spin("自主分值权重 %", 0, 150, 65)
        self.rate = select(["1×", "2×", "4×", "8×"])
        self.slider = add(QSlider(Qt.Horizontal))
        self.slider.sliderMoved.connect(self.seek)
        button("保存录像", self.save)
        button("打开录像", self.load)
        button("深 / 浅", self.theme)
        self.dark = False
        self.theme()
        self.keys = set()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)
        self.reset()

    def theme(self):
        self.dark = not self.dark
        bg, fg, panel = (
            ("#101b29", "#edf6ff", "#213348")
            if self.dark
            else ("#edf2f5", "#152a38", "#ffffff")
        )
        self.setStyleSheet(
            f'QWidget{{background:{bg};color:{fg};font:14px "Microsoft YaHei"}} QPushButton,QComboBox,QSpinBox,QTextBrowser{{background:{panel};border:1px solid #638493;border-radius:6px;padding:7px}} QPushButton:hover{{background:#27897e;color:white}}'
        )

    def reset(self):
        self.timer.stop()
        self.keys.clear()
        self.match = Match(
            self.seed.value(),
            [self.modes[w.currentIndex()] for w in (self.red, self.white)],
            self.gold.isChecked(),
            Config(
                speed=self.speed.value(),
                weight=self.weight.value() / 100,
                fov=self.fov.value(),
                ideal=self.ideal.isChecked(),
            ),
        )
        self.frames = [self.match.snapshot()]
        self.seek(0)

    def seek(self, i):
        self.timer.stop()
        self.play.setText(
            "播放" if i < len(self.frames) - 1 or not self.match else "启动"
        )
        self.index = i
        self.refresh()

    def refresh(self):
        self.state = s = self.frames[self.index]
        self.slider.setMaximum(len(self.frames) - 1)
        self.slider.setValue(self.index)
        self.board.update()
        phase = (
            "终场"
            if s["done"]
            else (
                "回放"
                if not self.match or self.index < len(self.frames) - 1
                else "实况"
            )
        )
        html = f"<h3>{phase}　{s['time']:.1f} 秒</h3><h1>红 {s['score'][0]}　:　{s['score'][1]} 白</h1>"
        for name, car, first in zip("红白", s["cars"], s["first"]):
            html += f'<hr><h3>{name}方 · {car[3]}</h3>{car[4]}　目标 {car[5] if car[5]!=None else "—"}<p>首次入区 {first or "—"} s　脱困 {car[7]}</p>'
            if "diagnostics" in s and car[3] != "manual":
                d = s["diagnostics"]["红白".index(name)]
                cool = " ".join(f"#{i} {v}s" for i, v in d["cool"].items()) or "—"
                html += f"""锁定 {d['lock']} s · 状态 {d['state']} s<br>
                推点距 {d['distance']} mm · 角差 {d['error']}°<br>
                净移 {d['net']} mm · 转动 {d['turn']}°<br>
                向门推进 {d['progress']} mm<br>
                最近恢复 {d['reason']} · 本轮 {d['tries']}<br>冷却 {cool}"""
        self.info.setHtml(
            html
            + f"<hr><h3>比赛分析</h3>车间接触 {s['hits']} 次<p>单车决策均值 {s['ms']:.3f} ms</p><p>推点绿圈可用，红圈不可达，黄圈拥挤。金圈为目标。</p>手动白车使用 W / S 前后，A / D 转向。"
        )

    def toggle(self):
        if self.timer.isActive():
            self.seek(self.index)
        else:
            if self.index == len(self.frames) - 1 and (
                not self.match or self.match.done
            ):
                self.index = 0
            self.timer.start(100)
            self.play.setText("暂停")
            self.setFocus()

    def keyPressEvent(self, e):
        self.keys.add(e.key())

    def keyReleaseEvent(self, e):
        self.keys.discard(e.key())

    def focusOutEvent(self, e):
        self.keys.clear()

    def advance(self):
        for _ in range(2 ** self.rate.currentIndex()):
            if self.index + 1 < len(self.frames):
                self.index += 1
                if self.index == len(self.frames) - 1:
                    self.seek(self.index)
                    return
            elif self.match and not self.match.done:
                k = self.keys
                self.match.step(
                    Command(600 * ((87 in k) - (83 in k)), 3 * ((65 in k) - (68 in k)))
                )
                self.frames.append(self.match.snapshot())
                self.index += 1
            else:
                self.seek(self.index)
                return
        self.refresh()

    def save(self):
        self.seek(self.index)
        path = QFileDialog.getSaveFileName(self, "保存", "match.json", "JSON (*.json)")[
            0
        ]
        if path:
            Path(path).write_text(json.dumps(self.frames), encoding="utf8")

    def load(self):
        self.seek(self.index)
        path = QFileDialog.getOpenFileName(self, "打开", "", "JSON (*.json)")[0]
        if path:
            try:
                frames = json.loads(Path(path).read_text(encoding="utf8"))
                if not frames or any(
                    set(f) - {"diagnostics"} != set(self.state) - {"diagnostics"}
                    for f in frames
                ):
                    raise ValueError()
            except (ValueError, TypeError, OSError):
                self.info.setText("录像格式错误")
                return
            self.frames = frames
            self.match = None
            self.seek(0)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = Window()
    w.show()
    sys.exit(app.exec())
