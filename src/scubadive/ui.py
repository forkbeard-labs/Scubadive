"""Small, non-activating review surface and original vector artwork."""

import sys
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QCursor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .actions import Problem

STYLE = """
QWidget { background: transparent; color: #edf7fc; font-size: 14px; }
QWidget#panel { background: #0c1825; border: 1px solid #2d4253; border-radius: 18px; }
QWidget#bar { background: #07111e; border-radius: 11px; }
QWidget#card { background: #132636; border-radius: 13px; border: 1px solid #273c4a; }
QLabel#brand { font-size: 18px; font-weight: bold; }
QLabel#title { font-size: 21px; font-weight: bold; }
QLabel#quiet { color: #adbfcd; font-size: 13px; }
QLabel#tag { color: #65e7ce; font-size: 12px; font-weight: bold; }
QLabel#error { color: #ffad94; }
QCheckBox { spacing: 8px; font-weight: 600; color: #c4d4e0; }
QCheckBox:checked { color: #65e7ce; }
QCheckBox::indicator { width: 16px; height: 16px; }
QCheckBox::indicator:unchecked { background: #07111e; border: 1px solid #8da6b5; border-radius: 4px; }
QComboBox { background: #07111e; border: 1px solid #375265; border-radius: 8px;
            padding: 5px 10px; color: #c4e8f1; font-weight: 600; }
QComboBox:focus { border: 1px solid #60e1c9; }
QComboBox::drop-down { border: none; width: 18px; }
QComboBox QAbstractItemView { background: #0c1825; color: #edf7fc; border: 1px solid #2d4253;
                              selection-background-color: #187a80; }
QLabel#warn { color: #ffd48a; font-size: 13px; font-weight: bold; }
QPushButton { background: #203549; border: 1px solid #324759; border-radius: 9px;
              font-weight: 600; padding: 9px 13px; }
QPushButton:hover { background: #2d475b; }
QPushButton:focus, QLineEdit:focus { border: 1px solid #60e1c9; }
QPushButton#primary { background: #61ebcd; border-color: #61ebcd; color: #06272a; }
QPushButton#primary:hover { background: #99f7e4; }
QPushButton#subtle, QPushButton#tab { background: transparent; border: none; color: #afc3d2; }
QPushButton#tab:checked, QPushButton#subtle:hover, QPushButton#tab:hover {
    background: #203549; color: white; }
QPushButton#chip { padding: 6px 10px; font-size: 13px; color: #c4e8f1; }
QPushButton#record { color: #ffb398; border-color: #ffb398; }
QLineEdit { background: #07111e; padding: 10px; border: 1px solid #375265;
            border-radius: 9px; selection-background-color: #187a80; }
QLabel#target, QPushButton#target { background: #103e47; border: 2px solid #63efcf;
                                   border-radius: 9px; padding: 8px; }
QLabel#note { background: #091a28; color: #c4d4e0; padding: 10px; border-radius: 9px; }
QPushButton:disabled { color: #788998; }
"""


def label(text="", name="", wrap=True):
    widget = QLabel(text)
    widget.setTextFormat(Qt.PlainText)
    widget.setObjectName(name)
    widget.setWordWrap(wrap)
    return widget


def button(text, fn, name=""):
    btn = QPushButton(text)
    btn.setObjectName(name)
    btn.setCursor(Qt.PointingHandCursor)
    if fn is not None:
        btn.clicked.connect(fn)
    return btn


def style(widget, name):
    widget.setObjectName(name)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def row(layout, spacing=8):
    line = QHBoxLayout()
    line.setSpacing(spacing)
    layout.addLayout(line)
    return line


def logo():
    img = QPixmap(80, 80)
    img.setDevicePixelRatio(2)
    img.fill(Qt.transparent)
    renderer = QSvgRenderer(str(Path(__file__).with_name("logo.svg")))
    p = QPainter(img)
    renderer.render(p, QRectF(2, 2, 36, 36))
    p.end()
    return img


class Reef(QWidget):
    """Practice log cover."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(105)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()), 10, 10)
        p.setClipPath(shape)
        w = self.width()
        g = QLinearGradient(20, 130, w, 0)
        g.setColorAt(0, QColor("#0a1f3d"))
        g.setColorAt(0.55, QColor("#106683"))
        g.setColorAt(1, QColor("#50d8cc"))
        p.fillRect(self.rect(), g)
        p.setPen(Qt.NoPen)
        for x, size in [(w - 64, 26), (w - 95, 9), (w + 4, 19), (w - 133, 11)]:
            path = QPainterPath(QPointF(x, 0))
            path.lineTo(x + size, 0)
            path.lineTo(x + size - 75, 109)
            path.lineTo(x - 120, 109)
            p.fillPath(path, QColor(193, 255, 248, 26))
        for offset, color in [(18, "#13546b"), (4, "#0b3c57"), (-7, "#0b2944")]:
            path = QPainterPath(QPointF(0, 102 - offset))
            path.cubicTo(130, 72 - offset, 260, 144, w, 91 - offset * 2)
            path.lineTo(w, 110)
            path.lineTo(0, 110)
            p.fillPath(path, QColor(color))
        p.save()
        p.translate(w - 107, 48)
        p.rotate(-12)
        ray = QPainterPath(QPointF(-20, -4))
        ray.cubicTo(-6, -9, 0, -36, 36, -25)
        ray.cubicTo(18, -22, 22, -10, 13, 0)
        ray.cubicTo(24, 6, 22, 25, 33, 30)
        ray.cubicTo(0, 31, -5, 9, -21, 5)
        ray.quadTo(-16, 0, -20, -4)
        p.fillPath(ray, QColor("#07223c"))
        tail = QPainterPath(QPointF(10, 0))
        tail.cubicTo(41, -4, 44, 16, 77, 12)
        p.setPen(QPen(QColor("#07223c"), 1.7))
        p.drawPath(tail)
        p.restore()
        p.setPen(QPen(QColor(211, 255, 245, 155), 1))
        for x, y, r in ((145, 39, 2), (149, 31, 3), (143, 18, 4), (45, 63, 2), (39, 53, 4)):
            p.drawEllipse(QPointF(w - x, y), r, r)
        p.setPen(QColor("#8ef7dc"))
        font = p.font()
        font.setBold(True)
        font.setPixelSize(11)
        font.setLetterSpacing(font.SpacingType.AbsoluteSpacing, 1.3)
        p.setFont(font)
        p.drawText(18, 31, "DIVE LOG   /   001")
        font.setLetterSpacing(font.SpacingType.AbsoluteSpacing, 0)
        font.setPixelSize(24)
        p.setFont(font)
        p.setPen(Qt.white)
        p.drawText(17, 63, "Manta Reef")
        p.end()


def exclude_from_capture(widget):
    """Keep Scubadive's own windows out of screenshots on Windows 10 2004 and later.

    The review panel and cursor can then stay visible while the screen is captured.
    """
    if sys.platform != "win32":
        return False
    import ctypes

    try:
        return bool(ctypes.windll.user32.SetWindowDisplayAffinity(int(widget.winId()), 0x11))
    except (AttributeError, OSError):
        return False


class Panel(QWidget):
    def __init__(self, passive=False):
        flags = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
        if passive:
            flags |= Qt.WindowDoesNotAcceptFocus | Qt.Tool
        super().__init__(None, flags)
        self.setWindowTitle("Scubadive")
        self.setWindowIcon(QIcon(logo()))
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating, passive)
        self.setStyleSheet(STYLE)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        panel = QWidget()
        panel.setObjectName("panel")
        outer.addWidget(panel)
        self.body = QVBoxLayout(panel)
        self.body.setContentsMargins(18, 16, 18, 18)
        self.body.setSpacing(12)

    def fit(self):
        self.ensurePolished()
        # Widgets that were just shown or hidden post layout requests. Handle them first,
        # or the window keeps the minimum height of the previous layout.
        QApplication.sendPostedEvents(None, QEvent.LayoutRequest)
        self.body.invalidate()
        self.layout().invalidate()
        self.layout().activate()
        self.resize(self.width(), self.layout().totalHeightForWidth(self.width()))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self.windowFlags() & Qt.WindowDoesNotAcceptFocus:
            self.windowHandle().startSystemMove()


def ring(p, x, y):
    p.setRenderHint(QPainter.Antialiasing)
    for color, size in [("#04121e", 6), ("#69ffdd", 3)]:
        p.setPen(QPen(QColor(color), size))
        p.drawEllipse(QPointF(x, y), 15, 15)
    p.drawPoint(QPointF(x, y))


class Marker(QWidget):
    """Scubadive's own cursor. It glides to each target so you can follow along."""

    SIZE = 48

    def __init__(self):
        super().__init__(
            None,
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.WindowTransparentForInput
            | Qt.WindowDoesNotAcceptFocus
            | Qt.Tool,
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.animation = QPropertyAnimation(self, b"pos")
        self.animation.setEasingCurve(QEasingCurve.InOutCubic)

    def glide(self, x, y, ms):
        """Move the ring's center to logical (x, y) from the pointer or its last spot."""
        half = self.SIZE // 2
        end = QPoint(round(x) - half, round(y) - half)
        self.animation.stop()
        if ms <= 0:
            self.move(end)
            self.show()
            return
        start = self.pos() if self.isVisible() else QCursor.pos() - QPoint(half, half)
        self.move(start)
        self.show()
        self.animation.setDuration(ms)
        self.animation.setStartValue(start)
        self.animation.setEndValue(end)
        self.animation.start()

    def hideEvent(self, event):
        self.animation.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        ring(painter, 24, 24)
        painter.end()


def wrap_exact(widget, text, width):
    """Keep long unbroken text visible, especially the actual keystrokes under review."""
    widget.ensurePolished()
    metrics = widget.fontMetrics()
    lines = [""]
    for char in text:
        if char == "\n":
            lines.append("")
            continue
        if metrics.horizontalAdvance(lines[-1] + char) > width:
            lines.append("")
        lines[-1] += char
    widget.setWordWrap(False)
    widget.setText("\n".join(lines))


class Review(Panel):
    """Non-activating status and approval panel. It never takes keyboard focus."""

    geometry_changed = Signal()

    def moveEvent(self, event):
        self.geometry_changed.emit()

    def resizeEvent(self, event):
        self.geometry_changed.emit()

    def __init__(self, stop, approve):
        super().__init__(True)
        self.setFixedWidth(390)
        self.title = label("", "tag")
        self.preview = label()
        self.preview.setAlignment(Qt.AlignCenter)
        self.action = label("", "brand")
        self.warning = label("", "warn")
        self.message = label("", "quiet")
        self.hint = label("", "quiet")
        for w in (self.title, self.preview, self.action, self.warning, self.message, self.hint):
            self.body.addWidget(w)
        actions = row(self.body)
        self.stop = button("Stop", stop)
        actions.addWidget(self.stop)
        self.approve = button("Approve once", approve, "primary")
        actions.addWidget(self.approve, 1)

    def present(
        self,
        title,
        message,
        frame=None,
        actions=(),
        more=True,
        *,
        automatic=False,
        warning="",
        hint="",
        approve="",
        stop="Stop",
        screen=None,
        target=None,
    ):
        """Show a status, or a step with its preview. `approve` overrides the button.
        The panel goes to the display holding `target`, on the side away from it."""
        self.title.setText(title)
        self.message.setText(message)
        self.warning.setText(warning)
        self.warning.setVisible(bool(warning))
        self.hint.setText(hint)
        self.hint.setVisible(bool(hint))
        self.stop.setText(stop)
        shown = bool(actions)
        self.preview.setVisible(shown)
        self.action.setVisible(shown)
        self.approve.setVisible(bool(approve) or (shown and not automatic))
        bounds = (screen or QApplication.primaryScreen()).availableGeometry()
        left = False
        if shown:
            first = actions[0]
            text = "\n".join(
                a.label if len(actions) == 1 else f"{i}. {a.label}"
                for i, a in enumerate(actions, 1)
            )
            image = frame.image
            pix = QPixmap.fromImage(image).scaled(
                352,
                110 if len(text) > 75 else 208,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
            if first.points:
                p = QPainter(pix)
                for x, y in first.points:
                    rx = (x + 0.5) / image.width()
                    ry = (y + 0.5) / image.height()
                    ring(p, rx * pix.width(), ry * pix.height())
                p.end()
                if target:
                    left = target[0] > bounds.center().x()
                else:
                    left = (first.x + 0.5) / image.width() > 0.5
            self.preview.setPixmap(pix)
            wrap_exact(self.action, text, 344)
            if first.kind == "point":
                default = "Next step" if more else "Finish"
            elif len(actions) > 1:
                default = f"Approve {len(actions)} steps"
            else:
                default = "Approve once"
            self.approve.setText(approve or default)
        elif approve:
            self.approve.setText(approve)
        self.fit()
        if self.height() > bounds.height() - 20:
            self.preview.hide()
            self.fit()
        if self.height() > bounds.height() - 20:
            raise Problem("The review does not fit on this display. Try a shorter request.")
        self.move(
            bounds.left() + 14 if left else bounds.right() - self.width() - 14, bounds.top() + 18
        )
        self.show()
