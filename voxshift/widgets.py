"""Нарисованные вручную виджеты: волна, индикаторы, переключатели, карточки."""
import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
                           QRadialGradient)
from PySide6.QtWidgets import QAbstractButton, QFrame, QHBoxLayout, QLabel, QSlider, QVBoxLayout, QWidget

VIOLET = QColor("#8b5cf6")
CYAN = QColor("#22d3ee")
PINK = QColor("#f472b6")
DIM = QColor("#232a3a")


def grad(x1, x2, y=0.0):
    g = QLinearGradient(x1, y, x2, y)
    g.setColorAt(0, VIOLET)
    g.setColorAt(1, CYAN)
    return g


def app_icon_pixmap(size=256):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, size, size)
    g.setColorAt(0, VIOLET)
    g.setColorAt(1, CYAN)
    p.setBrush(g)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(0, 0, size, size), size * 0.24, size * 0.24)
    p.setPen(QPen(Qt.white, size * 0.07, Qt.SolidLine, Qt.RoundCap))
    heights = [0.18, 0.38, 0.6, 0.38, 0.18]
    for i, h in enumerate(heights):
        x = size * (0.22 + i * 0.14)
        p.drawLine(QPointF(x, size * (0.5 - h / 2)), QPointF(x, size * (0.5 + h / 2)))
    p.end()
    return pm


class Waveform(QWidget):
    """Живая волна вашего голоса."""

    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.setMinimumHeight(120)
        self.smooth = np.zeros(256, np.float32)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        data = self.engine.scope.reshape(256, 4).mean(axis=1)
        self.smooth = self.smooth * 0.35 + data * 0.65
        d = np.clip(self.smooth * 3.0, -1, 1)
        mid = h / 2
        path = QPainterPath()
        n = len(d)
        for i, v in enumerate(d):
            # затухание к краям, чтобы волна выглядела как «капсула»
            env = math.sin(math.pi * i / (n - 1)) ** 0.7
            pt = QPointF(w * i / (n - 1), mid - v * env * h * 0.45)
            path.moveTo(pt) if i == 0 else path.lineTo(pt)
        p.setPen(QPen(QColor(255, 255, 255, 12), 1))
        p.drawLine(0, int(mid), w, int(mid))
        for width, alpha in ((10, 25), (5, 60), (2.2, 255)):
            g = grad(0, w)
            g.setColorAt(0, QColor(139, 92, 246, alpha))
            g.setColorAt(0.5, QColor(236, 72, 153, alpha))
            g.setColorAt(1, QColor(34, 211, 238, alpha))
            p.setPen(QPen(QBrush(g), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)
        p.end()


class LevelMeter(QWidget):
    def __init__(self, label, parent=None):
        super().__init__(parent)
        self.label = label
        self.value = 0.0
        self.peak = 0.0
        self.setFixedSize(150, 22)

    def set_db(self, db):
        v = max(0.0, min(1.0, (db + 60) / 60))
        self.value = max(v, self.value * 0.85)
        self.peak = max(v, self.peak - 0.01)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor("#8a93a6"))
        f = p.font()
        f.setPointSizeF(8.5)
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(0, 0, 34, 22), Qt.AlignVCenter | Qt.AlignLeft, self.label)
        r = QRectF(36, 8, self.width() - 38, 6)
        p.setPen(Qt.NoPen)
        p.setBrush(DIM)
        p.drawRoundedRect(r, 3, 3)
        fill = QRectF(r.x(), r.y(), r.width() * self.value, r.height())
        g = grad(r.x(), r.right())
        if self.value > 0.95:
            g.setColorAt(1, QColor("#ff4d6d"))
        p.setBrush(g)
        p.drawRoundedRect(fill, 3, 3)
        p.setBrush(Qt.white)
        p.drawRoundedRect(QRectF(r.x() + r.width() * self.peak - 1.5, r.y() - 1, 3, r.height() + 2), 1.5, 1.5)
        p.end()


class Toggle(QAbstractButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(46, 26)
        self._pos = 0.0
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(160)
        self.anim.valueChanged.connect(self._set)
        self.toggled.connect(self._animate)

    def _animate(self, on):
        self.anim.stop()
        self.anim.setStartValue(self._pos)
        self.anim.setEndValue(1.0 if on else 0.0)
        self.anim.start()

    def _set(self, v):
        self._pos = float(v)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 0, self.width(), self.height())
        p.setPen(Qt.NoPen)
        p.setBrush(DIM)
        p.drawRoundedRect(r, 13, 13)
        if self._pos > 0:
            p.setOpacity(self._pos)
            p.setBrush(grad(0, self.width()))
            p.drawRoundedRect(r, 13, 13)
            p.setOpacity(1)
        x = 3 + self._pos * (self.width() - 26)
        p.setBrush(Qt.white)
        p.drawEllipse(QRectF(x, 3, 20, 20))
        p.end()


class PowerButton(QAbstractButton):
    """Большая кнопка вкл/выкл эффекта. Светится в такт голосу."""

    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(132, 132)
        self.glow = 0.0

    def tick(self):
        lvl = max(0.0, min(1.0, (self.engine.level_out + 50) / 50)) if self.isChecked() else 0.0
        self.glow = self.glow * 0.8 + lvl * 0.2
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        on = self.isChecked()
        if on:
            rg = QRadialGradient(c, 66)
            rg.setColorAt(0.55, QColor(139, 92, 246, int(90 + 120 * self.glow)))
            rg.setColorAt(1, QColor(34, 211, 238, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(rg)
            p.drawEllipse(c, 66, 66)
        p.setPen(Qt.NoPen)
        if on:
            g = QLinearGradient(c.x() - 40, c.y() - 40, c.x() + 40, c.y() + 40)
            g.setColorAt(0, VIOLET)
            g.setColorAt(1, CYAN)
            p.setBrush(g)
        else:
            p.setBrush(QColor("#1a1f2c"))
        p.drawEllipse(c, 42, 42)
        if not on:
            p.setPen(QPen(QColor("#2a3145"), 2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, 42, 42)
        p.setPen(QPen(Qt.white if on else QColor("#5b6478"), 5, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(c.x() - 17, c.y() - 15, 34, 34), 120 * 16, 300 * 16)
        p.drawLine(QPointF(c.x(), c.y() - 20), QPointF(c.x(), c.y() - 4))
        p.end()


class Card(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("card")


def title_label(text, size=15, bold=True, color=None):
    lb = QLabel(text)
    lb.setStyleSheet(f"font-size:{size}px; font-weight:{800 if bold else 400};" + (f"color:{color};" if color else ""))
    return lb


def muted(text, size=12):
    lb = QLabel(text)
    lb.setWordWrap(True)
    lb.setStyleSheet(f"color:#8a93a6; font-size:{size}px;")
    return lb


class PresetCard(QFrame):
    clicked = Signal()
    right_clicked = Signal()

    def __init__(self, name, emoji, desc, parent=None):
        super().__init__(parent)
        self.setObjectName("preset")
        self.setCursor(Qt.PointingHandCursor)
        self.setProperty("selected", False)
        self.setFixedHeight(118)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(2)
        em = QLabel(emoji)
        em.setStyleSheet("font-size:30px; background:transparent;")
        lay.addWidget(em)
        lay.addStretch()
        lay.addWidget(title_label(name, 15))
        d = muted(desc, 11)
        lay.addWidget(d)
        self.name = name

    def set_selected(self, on):
        self.setProperty("selected", on)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()
        elif e.button() == Qt.RightButton:
            self.right_clicked.emit()


class ParamSlider(QWidget):
    """Подпись + значение + ползунок. Работает с дробными значениями."""

    changed = Signal(str, float)
    STEPS = 1000

    def __init__(self, key, label, lo, hi, unit, parent=None):
        super().__init__(parent)
        self.key, self.lo, self.hi, self.unit = key, lo, hi, unit
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        top = QHBoxLayout()
        top.addWidget(muted(label, 12))
        top.addStretch()
        self.val = QLabel()
        self.val.setStyleSheet("font-weight:700; color:#e6e9f2;")
        top.addWidget(self.val)
        lay.addLayout(top)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, self.STEPS)
        self.slider.valueChanged.connect(self._moved)
        lay.addWidget(self.slider)

    def value(self):
        return self.lo + (self.hi - self.lo) * self.slider.value() / self.STEPS

    def set_value(self, v):
        self.slider.blockSignals(True)
        self.slider.setValue(round((v - self.lo) / (self.hi - self.lo) * self.STEPS))
        self.slider.blockSignals(False)
        self._label(v)

    def _label(self, v):
        if self.unit == "%":
            t = f"{v * 100:.0f}%"
        elif self.unit == "дБ":
            t = f"{v:+.1f} дБ"
        elif self.unit == "гейт":
            t = "выкл" if v <= -79 else f"{v:.0f} дБ"
        else:
            t = f"{v:.0f} {self.unit}"
        self.val.setText(t)

    def _moved(self):
        v = self.value()
        self._label(v)
        self.changed.emit(self.key, v)
