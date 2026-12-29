"""The icon, drawn here so its state can be shown on it at any size."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF

BADGES = {"scanning": "#f5a623", "failed": "#d93025"}


def draw(size: int, state: str = "ready") -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 64, size / 64)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#7d8590" if state == "disconnected" else "#1f6fd1"))
    p.drawRoundedRect(QRectF(3, 3, 58, 58), 13, 13)
    # A sheet with lines of text, going into a scanner
    p.setBrush(QColor("white"))
    p.drawPolygon(QPolygonF([QPointF(20, 10), QPointF(44, 10), QPointF(44, 38), QPointF(20, 38)]))
    p.setPen(QPen(QColor("#9fb8d8"), 3))
    for y in (17, 24, 31):
        p.drawLine(QPointF(25, y), QPointF(39, y))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#0c2f5c" if state != "disconnected" else "#3d434b"))
    p.drawRoundedRect(QRectF(11, 36, 42, 17), 5, 5)
    p.setBrush(QColor("#7ee0ff" if state != "disconnected" else "#a9b0b8"))
    p.drawEllipse(QPointF(45, 44.5), 3, 3)
    if state in BADGES:
        p.setPen(QPen(QColor("white"), 3))
        p.setBrush(QColor(BADGES[state]))
        p.drawEllipse(QPointF(49, 15), 12, 12)
    p.end()
    return pixmap


def icon(state: str = "ready") -> QIcon:
    result = QIcon()
    for size in (16, 22, 24, 32, 48, 64, 128, 256):
        result.addPixmap(draw(size, state))
    return result
