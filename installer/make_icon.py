"""Draws the app icon: a phone standing on a shelf. Run it after changing the design."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter

app = QGuiApplication(sys.argv)
image = QImage(256, 256, QImage.Format.Format_ARGB32)
image.fill(Qt.GlobalColor.transparent)
p = QPainter(image)
p.setRenderHint(QPainter.RenderHint.Antialiasing)
p.setPen(Qt.PenStyle.NoPen)


def box(color, x, y, w, h, r):
    p.setBrush(QColor(color))
    p.drawRoundedRect(QRectF(x, y, w, h), r, r)


box("#ffb82e", 0, 0, 256, 256, 58)
box("#151829", 34, 194, 188, 18, 9)
p.save()
p.translate(92, 194)
p.rotate(-9)
box("#151829", -34, -146, 76, 144, 16)
box("#eef0fb", -24, -134, 56, 112, 8)
p.restore()
box("#151829", 126, 98, 92, 96, 16)
box("#5fe3bb", 137, 109, 70, 64, 8)
p.end()
assets = Path(__file__).parents[1] / "androlator" / "assets"
image.save(str(assets / "androlator.png"))
image.save(str(assets / "androlator.ico"))
