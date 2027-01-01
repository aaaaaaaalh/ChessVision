from app import QApplication, Window, Path, QFileDialog
from PySide6.QtTest import QTest
from tempfile import TemporaryDirectory
from unittest.mock import patch

a = QApplication([])
w = Window()
w.show()
QTest.qWait(300)
print(a.platformName())
w.play.click()
QTest.qWait(1100)
w.play.click()
n = w.index
assert n > 0
for name in ["dark", "light"]:
    a.processEvents()
    assert w.grab().save(str(Path(__file__).with_name(name + ".png")))
    w.theme()
with TemporaryDirectory() as d:
    path = str(Path(d) / "test.json")
    with patch.object(QFileDialog, "getSaveFileName", return_value=(path, "")):
        w.save()
    w.reset()
    with patch.object(QFileDialog, "getOpenFileName", return_value=(path, "")):
        w.load()
    assert w.match is None and len(w.frames) == n + 1
    w.rate.setCurrentIndex(2)
    w.toggle()
    QTest.qWait(170)
    assert w.index >= 4
    w.reset()
    assert w.index == 0
print("GUI PASS")
