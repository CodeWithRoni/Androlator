"""The phone drawings and small shared pieces of the window."""
from PySide6.QtCore import (QEasingCurve, QObject, QPointF, QPropertyAnimation, QRectF, QSize,
                            Qt, QTimer, Signal)
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from . import theme

STATUS = {"off": ("Off", theme.HAZE), "working": ("Working", theme.AMBER),
          "starting": ("Starting", theme.AMBER), "on": ("Running", theme.MINT)}


class Bridge(QObject):
    """Runs a callable in the window's thread: bridge.call.emit(function)."""
    call = Signal(object)

    def __init__(self):
        super().__init__()
        self.call.connect(lambda function: function(), Qt.ConnectionType.QueuedConnection)


def label(text="", role=None, wrap=False):
    result = QLabel(text)
    if role:
        result.setProperty("role", role)
    result.setWordWrap(wrap)
    return result


def field_label(text=""):
    """A label that lines up with the middle of the field next to it."""
    result = label(text)
    result.setMinimumHeight(36)
    return result


class IconButton(QPushButton):
    """Keeps some space between the icon and the text."""

    def setText(self, text):
        super().setText("\u2002" + text)


def button(text, command, icon=None, kind=None):
    result = IconButton() if icon else QPushButton()
    result.setText(text)
    if kind:
        result.setProperty("kind", kind)
    if icon:
        color = {"go": "#241800", "danger": theme.ROSE}.get(kind, theme.PAPER)
        result.setIcon(theme.icon(icon, color, 18))
        result.setIconSize(QSize(18, 18))
    result.setCursor(Qt.CursorShape.PointingHandCursor)
    result.clicked.connect(lambda: command())
    return result


def tool(text, icon, command):
    result = QToolButton()
    result.setText(text)
    result.setIcon(theme.icon(icon, theme.PAPER, 22))
    result.setIconSize(QSize(22, 22))
    result.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
    result.setCursor(Qt.CursorShape.PointingHandCursor)
    result.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    result.clicked.connect(lambda: command())
    return result


def combo(values, command=None):
    result = QComboBox()
    result.addItems(values)
    result.setMinimumWidth(230)
    if command:
        result.activated.connect(lambda _: command())
    return result


def row(*items, spacing=8):
    """Widgets side by side; None is a stretch."""
    layout = QHBoxLayout()
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(spacing)
    for item in items:
        if item is None:
            layout.addStretch(1)
        elif isinstance(item, QWidget):
            layout.addWidget(item)
        else:
            layout.addLayout(item)
    return layout


class PhoneView(QWidget):
    """A phone in its real proportions, with a live picture of its screen."""
    touched = Signal(float, float, bool)  # position on the picture, finger down
    start = Signal()

    def __init__(self, size, large=False):
        super().__init__()
        self.phone_size, self.large = size, large
        self.state, self.image = "off", None
        self.sweep = 0.0
        self.pressed = False
        self.timer = QTimer(self, interval=33)
        self.timer.timeout.connect(self.animate)
        if large:
            self.setMinimumSize(280, 220)
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.setFixedSize(76, 76)
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def show_phone(self, size, state, image=None):
        self.phone_size, self.state = size, state
        self.image = image if state == "on" else None
        busy = state in ("starting", "working")
        if busy != self.timer.isActive():
            self.timer.start() if busy else self.timer.stop()
        if self.large:
            self.setAccessibleName(f"Phone screen, {STATUS[state][0]}")
        self.update()

    def set_image(self, image):
        self.image = image
        self.update()

    def animate(self):
        self.sweep = (self.sweep + 0.018) % 1.0
        if self.isVisible():
            self.update()

    def screen_rect(self):
        w, h = self.phone_size
        if self.image is not None:  # follow a rotated picture
            w, h = self.image.width(), self.image.height()
        edge = 11 if self.large else 4
        room = QRectF(self.rect()).adjusted(edge + 1, edge + 1, -edge - 1, -edge - 1)
        scale = min(room.width() / w, room.height() / h)
        size = QSize(max(int(w * scale), 1), max(int(h * scale), 1))
        return QRectF(room.center().x() - size.width() / 2,
                      room.center().y() - size.height() / 2, size.width(), size.height())

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        screen = self.screen_rect()
        edge, corner = (11, 26) if self.large else (4, 10)
        body = screen.adjusted(-edge, -edge, edge, edge)
        painter.setPen(QPen(QColor("#4b527e"), 1.5))
        painter.setBrush(QColor("#0b0d18"))
        painter.drawRoundedRect(body, corner, corner)
        path = QPainterPath()
        path.addRoundedRect(screen, corner - edge, corner - edge)
        painter.setClipPath(path)
        if self.image is not None:
            painter.drawImage(screen, self.image)
        else:
            painter.fillRect(screen, QColor(theme.DUSK if self.state == "off" else "#232845"))
            if self.state in ("starting", "working"):
                self.paint_sweep(painter, screen)
            elif self.state == "on":
                self.paint_centre(painter, screen, None, "Waiting for the picture")
            else:
                self.paint_centre(painter, screen, "power", "Start this phone")
        painter.end()

    def paint_sweep(self, painter, screen):
        at = self.sweep * 1.6 - 0.3
        glow = QLinearGradient(screen.topLeft(), screen.bottomRight())
        color = QColor(theme.AMBER)
        for offset, alpha in ((-0.22, 0), (0, 105), (0.22, 0)):
            color.setAlpha(alpha)
            glow.setColorAt(min(max(at + offset, 0), 1), color)
        painter.fillRect(screen, glow)
        if self.large:
            self.paint_centre(painter, screen, None, "Starting Android"
                              if self.state == "starting" else "Working")

    def paint_centre(self, painter, screen, icon, text):
        if not self.large:
            if icon:
                size = 16
                painter.drawPixmap(QPointF(screen.center().x() - size / 2,
                                           screen.center().y() - size / 2),
                                   theme.pixmap(icon, "#646b92", size))
            return
        centre = screen.center()
        if icon:
            painter.drawPixmap(QPointF(centre.x() - 22, centre.y() - 40),
                               theme.pixmap(icon, theme.AMBER, 44))
        painter.setPen(QColor(theme.PAPER))
        font = QFont("Bricolage Grotesque")
        font.setPixelSize(17)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(QRectF(screen.left(), centre.y() + (14 if icon else -14),
                                screen.width(), 28), Qt.AlignmentFlag.AlignCenter, text)

    # The large phone passes touches on.

    def send(self, event, down):
        screen = self.screen_rect()
        x = (event.position().x() - screen.left()) / screen.width()
        y = (event.position().y() - screen.top()) / screen.height()
        self.touched.emit(min(max(x, 0), 1), min(max(y, 0), 1), down)

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or not self.large \
                or not self.screen_rect().contains(event.position()):
            return
        if self.state == "off":
            self.start.emit()
        elif self.state == "on":
            self.pressed = True
            self.send(event, True)

    def mouseMoveEvent(self, event):
        if self.pressed:
            self.send(event, True)

    def mouseReleaseEvent(self, event):
        if self.pressed:
            self.pressed = False
            self.send(event, False)


class ShelfItem(QFrame):
    """One phone on the shelf."""
    clicked = Signal(str, bool)
    opened = Signal(str)

    def __init__(self, phone):
        super().__init__()
        self.name = phone["name"]
        self.view = PhoneView((phone["width"], phone["height"]))
        self.title, self.status = label(), label()
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addStretch()
        text.addWidget(self.title)
        text.addWidget(self.status)
        text.addStretch()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 10, 6)
        layout.setSpacing(12)
        layout.addWidget(self.view)
        layout.addLayout(text, 1)
        self.setObjectName("item")
        self.setFixedHeight(90)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def show_phone(self, phone, state, selected):
        self.view.show_phone((phone["width"], phone["height"]), state, self.view.image)
        self.title.setText(phone["title"])
        self.title.setToolTip(phone["title"])
        self.setAccessibleName(f"{phone['title']}, {STATUS[state][0]}")
        self.title.setStyleSheet("font-weight: 700;")
        text, color = STATUS[state]
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {color};")
        back = theme.SLATE if selected else "transparent"
        bar = theme.AMBER if selected else "transparent"
        self.setStyleSheet(
            f"#item {{ background: {back}; border-radius: 12px; border: 1px solid transparent; }}"
            f"#item:hover {{ background: {theme.SLATE}; }}"
            f"#item:focus {{ border-color: {bar if selected else theme.HAZE}; }}")

    def mousePressEvent(self, event):
        many = event.modifiers() & (Qt.KeyboardModifier.ControlModifier
                                    | Qt.KeyboardModifier.ShiftModifier)
        self.clicked.emit(self.name, bool(many))

    def mouseDoubleClickEvent(self, _):
        self.opened.emit(self.name)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit(self.name, False)
        else:
            super().keyPressEvent(event)


class Tabs(QWidget):
    """Page names with a bar that slides to the chosen one."""
    changed = Signal(int)

    def __init__(self, names):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 4)
        layout.setSpacing(0)
        self.buttons = []
        for i, name in enumerate(names):
            tab = button(name, lambda i=i: self.select(i), kind="tab")
            tab.setCheckable(True)
            layout.addWidget(tab)
            self.buttons.append(tab)
        layout.addStretch()
        self.bar = QFrame(self)
        self.bar.setStyleSheet(f"background: {theme.AMBER}; border-radius: 1px;")
        self.motion = QPropertyAnimation(self.bar, b"geometry", self)
        self.motion.setDuration(180)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.index = 0
        self.buttons[0].setChecked(True)

    def target(self):
        tab = self.buttons[self.index]
        rect = tab.geometry()
        rect.setWidth(rect.width() - 22)  # the space between names
        rect.setTop(self.height() - 3)
        rect.setHeight(3)
        return rect

    def select(self, index):
        self.index = index
        for i, tab in enumerate(self.buttons):
            tab.setChecked(i == index)
        self.motion.stop()
        self.motion.setStartValue(self.bar.geometry())
        self.motion.setEndValue(self.target())
        self.motion.start()
        self.changed.emit(index)

    def resizeEvent(self, _):
        self.layout().activate()
        self.motion.stop()
        self.bar.setGeometry(self.target())
