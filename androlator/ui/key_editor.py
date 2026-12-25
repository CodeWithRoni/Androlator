"""Place game controls on a picture of the phone."""
import json

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QDialog, QFormLayout, QHBoxLayout, QVBoxLayout, QWidget

from .. import core, inputs
from . import theme
from .widgets import button, combo, field_label, label

KINDS = {"Tap": "tap", "Rapid fire": "rapid", "Swipe": "swipe",
         "Joystick": "stick", "Mouse aim": "aim", "Macro": "macro"}
COLORS = {"tap": theme.MINT, "rapid": theme.AMBER, "swipe": "#74c7ff",
          "stick": "#c3a2ff", "aim": theme.ROSE, "macro": "#fff08a"}
MODIFIERS = {Qt.Key.Key_Shift: "Shift", Qt.Key.Key_Control: "Ctrl", Qt.Key.Key_Alt: "Alt"}


def check_controls(controls):
    """Return the controls of a file, or raise when something is missing."""
    result = []
    for c in controls:
        kind = c["type"]
        clean = {"type": kind, "x": float(c["x"]), "y": float(c["y"])}
        if not (0 <= clean["x"] <= 1 and 0 <= clean["y"] <= 1):
            raise ValueError
        if kind == "stick":
            if len(c["keys"]) != 4:
                raise ValueError
            clean.update(keys=[str(k) for k in c["keys"]], r=float(c["r"]))
        elif kind in COLORS:
            clean["key"] = str(c["key"])
        else:
            raise ValueError
        if kind == "swipe":
            if c["dir"] not in ("up", "down", "left", "right"):
                raise ValueError
            clean["dir"] = c["dir"]
        elif kind == "aim":
            clean["speed"] = float(c["speed"])
        elif kind == "macro":
            clean["macro"] = str(c["macro"])
        result.append(clean)
    return result


def macro_names():
    return sorted(f.stem for f in core.MACROS.glob("*.json"))


def key_text(control):
    if control.get("keys") == inputs.STICKS["WASD"]:
        return "WASD"
    return "Arrows" if "keys" in control else control["key"] or "?"


class Canvas(QWidget):
    pressed = Signal(float, float)
    moved = Signal(float, float)
    removed = Signal(float, float)

    def __init__(self, image, room):
        super().__init__()
        self.image = image
        size = image.size().scaled(room, Qt.AspectRatioMode.KeepAspectRatio)
        self.setFixedSize(size)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.controls, self.current = [], None

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(self.rect(), self.image)
        painter.fillRect(self.rect(), QColor(10, 12, 24, 90))
        font = QFont("Figtree")
        font.setPixelSize(14)
        font.setBold(True)
        painter.setFont(font)
        for c in self.controls:
            centre = QPointF(c["x"] * self.width(), c["y"] * self.height())
            chosen = c is self.current
            painter.setPen(QPen(QColor(COLORS[c["type"]]), 3.5 if chosen else 1.8))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            if c["type"] == "stick":
                r = c["r"] * min(self.width(), self.height())
                painter.drawEllipse(centre, r, r)
            text = key_text(c)
            half = max(17, painter.fontMetrics().horizontalAdvance(text) / 2 + 11)
            box = QRectF(centre.x() - half, centre.y() - 17, half * 2, 34)
            painter.setBrush(QColor(theme.NIGHT))
            painter.drawRoundedRect(box, 17, 17)
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        painter.end()

    def place(self, event):
        return (min(max(event.position().x() / self.width(), 0), 1),
                min(max(event.position().y() / self.height(), 0), 1))

    def mousePressEvent(self, event):
        signal = self.removed if event.button() == Qt.MouseButton.RightButton else self.pressed
        signal.emit(*self.place(event))

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.moved.emit(*self.place(event))


class KeyEditor(QDialog):
    def __init__(self, parent, phone, image):
        super().__init__(parent)
        self.setWindowTitle(f"Controls for {phone['title']}")
        self.controls = json.loads(json.dumps(phone["keys"]))
        self.current = None
        screen = self.screen().availableSize()
        self.canvas = Canvas(image, screen * 0.66)
        self.canvas.pressed.connect(self.on_press)
        self.canvas.moved.connect(self.on_move)
        self.canvas.removed.connect(self.on_remove)

        self.kind = combo(list(KINDS), self.deselect)
        self.key = combo(["", *inputs.EXTRA_KEYS], self.on_pick_key)
        self.detail = combo([], self.on_detail)
        self.detail_label = field_label()
        for box in (self.kind, self.key, self.detail):
            box.setMinimumWidth(170)
            # The keyboard is for choosing keys here, not for the lists.
            box.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.hint = label("", "quiet", True)
        self.save = button("Save controls", self.on_save, "check", "go")
        cancel = button("Cancel", self.reject)
        for b in (self.save, cancel):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setAutoDefault(False)

        side = QVBoxLayout()
        side.addWidget(label("Add a control", "heading"))
        steps = label("1. Choose a type.\n2. Click its spot on the picture.\n"
                      "3. Press the key to use.\n\nDrag to move. Right-click to remove.",
                      "quiet")
        side.addWidget(steps)
        side.addSpacing(8)
        form = QFormLayout()
        form.setSpacing(10)
        form.addRow(field_label("Type"), self.kind)
        form.addRow(field_label("Key"), self.key)
        form.addRow(self.detail_label, self.detail)
        side.addLayout(form)
        self.hint.setFixedWidth(260)
        side.addWidget(self.hint)
        side.addStretch()
        side.addWidget(self.save)
        side.addWidget(cancel)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(22)
        layout.addWidget(self.canvas)
        layout.addLayout(side)
        self.refresh()
        self.setFocus()

    def at(self, x, y):
        for c in reversed(self.controls):
            if abs(c["x"] - x) * self.canvas.width() < 22 \
                    and abs(c["y"] - y) * self.canvas.height() < 22:
                return c
        return None

    def deselect(self):
        self.current = None
        self.refresh()

    def on_press(self, x, y):
        self.current = self.at(x, y) or self.make(KINDS[self.kind.currentText()], x, y)
        self.refresh()

    def on_move(self, x, y):
        if self.current:
            self.current.update(x=x, y=y)
            self.refresh()

    def on_remove(self, x, y):
        control = self.at(x, y)
        if control:
            self.controls = [c for c in self.controls if c is not control]
            self.current = None
            self.refresh()

    def make(self, kind, x, y):
        if kind in ("stick", "aim"):  # one of each
            self.controls = [c for c in self.controls if c["type"] != kind]
        control = {"type": kind, "x": x, "y": y}
        control.update({
            "stick": {"keys": inputs.STICKS["WASD"], "r": 0.12},
            "swipe": {"key": "", "dir": "up"},
            "aim": {"key": "`", "speed": 1.0},
            "macro": {"key": "", "macro": next(iter(macro_names()), "")},
        }.get(kind, {"key": ""}))
        self.controls.append(control)
        return control

    def keyPressEvent(self, event):
        name = MODIFIERS.get(event.key())
        # On Windows this is the same code that the keyboard hook gets.
        code = event.nativeVirtualKey()
        self.assign(name or inputs.key_name(code))

    def event(self, event):
        # Tab is a key to assign, not a step to the next field.
        if event.type() == event.Type.KeyPress and event.key() == Qt.Key.Key_Tab:
            self.assign("Tab")
            return True
        return super().event(event)

    def on_pick_key(self):
        if self.key.currentText():
            self.assign(self.key.currentText())

    def assign(self, name):
        if self.current and "key" in self.current and name != inputs.SWITCH_KEY:
            self.current["key"] = name
            self.refresh()

    def details(self):
        """(label, choices, value, setter) of the selected control's option."""
        c = self.current
        if not c:
            return None
        if c["type"] == "stick":
            name = next((n for n, k in inputs.STICKS.items() if k == c["keys"]), "WASD")
            return ("Keys", list(inputs.STICKS), name,
                    lambda v: c.update(keys=inputs.STICKS[v]))
        if c["type"] == "swipe":
            return ("Direction", ["up", "down", "left", "right"], c["dir"],
                    lambda v: c.update(dir=v))
        if c["type"] == "aim":
            return ("Speed", ["0.5", "0.75", "1.0", "1.5", "2.0", "3.0"], str(c["speed"]),
                    lambda v: c.update(speed=float(v)))
        if c["type"] == "macro":
            return "Macro", macro_names(), c["macro"], lambda v: c.update(macro=v)
        return None

    def on_detail(self):
        self.details()[3](self.detail.currentText())
        self.refresh()

    def refresh(self):
        c, details = self.current, self.details()
        self.canvas.controls, self.canvas.current = self.controls, c
        self.canvas.update()
        name = c.get("key", "") if c else ""
        if self.key.findText(name) < 0:
            self.key.addItem(name)
        self.key.setCurrentText(name)
        self.key.setEnabled(bool(c and "key" in c))
        self.detail_label.setText(details[0] if details else "")
        self.detail.setVisible(bool(details))
        self.detail.clear()
        if details:
            self.detail.addItems(details[1])
            self.detail.setCurrentText(details[2])
        self.hint.setText(
            "" if not c else
            "Press this key in the game to aim with the mouse, and again to get the "
            "pointer back. While aiming, MouseLeft and MouseRight work as keys."
            if c["type"] == "aim" else
            "Record a macro first." if c["type"] == "macro" and not c["macro"] else
            "Now press a key." if c.get("key") == "" else "")

    def on_save(self):
        if any(c.get("key") == "" or c.get("macro") == "" for c in self.controls):
            self.hint.setText("Some controls have no key or macro yet. Set it, or remove "
                              "them with a right-click.")
            return
        self.accept()
