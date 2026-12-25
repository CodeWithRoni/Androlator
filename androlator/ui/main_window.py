"""The main window: a shelf of phones, and everything for the chosen one."""
import json
import os
import re
import threading
import time
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer
from PySide6.QtGui import QIcon, QImage
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QFileDialog, QFormLayout, QFrame,
                               QGridLayout, QHBoxLayout, QInputDialog, QLineEdit,
                               QListWidget, QMainWindow, QMessageBox, QPlainTextEdit,
                               QProgressBar, QScrollArea, QStackedWidget, QVBoxLayout,
                               QWidget)

from .. import ASSETS, core, inputs, rooting
from . import theme
from .key_editor import KINDS, KeyEditor, check_controls, key_text, macro_names
from .setup import SetupPage
from .widgets import (Bridge, PhoneView, ShelfItem, Tabs, button, combo, field_label, label,
                      row, tool)

FINGER = 50  # touches on the picture in this window


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Androlator")
        self.resize(1180, 780)
        self.setMinimumSize(980, 640)
        self.bridge = Bridge()
        self.phones = core.load_phones()
        self.names = [self.phones[0]["name"]] if self.phones else []  # selected
        self.devices = {}       # phone name -> core.Device
        self.touches = {}       # phone name -> inputs.Touch
        self.images = {}        # phone name -> last picture
        self.items = {}         # phone name -> ShelfItem
        self.busy_phones = set()
        self.busy = 0
        self.closing = False
        self.hidden = []        # windows hidden by the boss key
        self.sync = self.recorder = self.player = None
        self.hub = inputs.InputHub(self.post_log)
        self.hub.on_boss = lambda: self.post(self.toggle_windows)
        if inputs.WINDOWS:
            inputs.start_windows_input(self.hub)

        self.build()
        self.fill_shelf()
        self.watch = QTimer(self, interval=200)
        self.watch.timeout.connect(self.check_devices)
        self.watch.start()
        self.preview_wanted = threading.Event()
        self.showing = True     # threads must not ask the window itself
        threading.Thread(target=self.preview_loop, daemon=True).start()

    # ---------- threads and messages ----------

    def post(self, function):
        self.bridge.call.emit(function)

    def log(self, text):
        self.latest.setText(text.splitlines()[0])
        self.latest.setStyleSheet("")
        self.history.appendPlainText(time.strftime("%H:%M  ") + text)

    def post_log(self, text):
        self.post(lambda: self.log(text))

    def background(self, work, then=None, phone=None):
        """Run work() in a thread, then then(result) in the window."""
        self.busy += 1
        if phone:
            self.busy_phones.add(phone["name"])
        self.refresh()

        def finish(result, error):
            self.busy -= 1
            if phone:
                self.busy_phones.discard(phone["name"])
            if not self.busy:
                self.bar.hide()
            if error:
                self.show_error(error)
            elif then:
                then(result)
            self.refresh()

        def target():
            result = error = None
            try:
                result = work()
            except Exception as e:  # shown to the person in finish()
                error = e
            self.post(lambda: finish(result, error))
        threading.Thread(target=target, daemon=True).start()

    def report(self, text, fraction):
        def show():
            self.bar.show()
            self.bar.setValue(int(fraction * 1000))
            self.latest.setText(f"{text}  {fraction:.0%}")
        self.post(show)

    def show_error(self, error):
        self.log(str(error))
        self.latest.setStyleSheet(f"color: {theme.ROSE};")
        box = QMessageBox(self)
        box.setWindowTitle("Androlator")
        box.setText(str(error))
        box.exec()

    def confirm(self, text, action, danger=False):
        box = QMessageBox(self)
        box.setWindowTitle("Androlator")
        box.setText(text)
        yes = box.addButton(action, QMessageBox.ButtonRole.AcceptRole)
        yes.setProperty("kind", "danger" if danger else "go")
        no = box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(no if danger else yes)
        box.exec()
        return box.clickedButton() is yes

    def ask(self, text, value=""):
        answer, ok = QInputDialog.getText(self, "Androlator", text, text=value)
        return answer.strip() if ok else ""

    # ---------- layout ----------

    def build(self):
        centre = QWidget()
        self.setCentralWidget(centre)
        outer = QHBoxLayout(centre)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self.build_shelf())
        right = QVBoxLayout()
        right.setSpacing(0)
        outer.addLayout(right, 1)
        self.views = QStackedWidget()
        self.setup_page = SetupPage()
        self.setup_page.finished.connect(self.on_setup_finished)
        for page in (self.framed(self.setup_page), self.build_empty(), self.build_phone()):
            self.views.addWidget(page)
        right.addWidget(self.views, 1)
        right.addWidget(self.build_activity())

    @staticmethod
    def framed(widget):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(56, 56, 56, 32)
        layout.addWidget(widget)
        widget.setMaximumWidth(620)
        return page

    def build_shelf(self):
        shelf = QFrame()
        shelf.setObjectName("shelf")
        shelf.setFixedWidth(268)
        layout = QVBoxLayout(shelf)
        layout.setContentsMargins(14, 20, 14, 14)
        layout.setSpacing(6)
        brand = label("Androlator")
        brand.setObjectName("brand")
        brand.setContentsMargins(8, 0, 0, 8)
        logo = label()
        logo.setPixmap(QIcon(str(ASSETS / "androlator.png")).pixmap(30, 30))
        logo.setContentsMargins(8, 0, 0, 8)
        layout.addLayout(row(logo, brand, None, spacing=4))
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inside = QWidget()
        self.shelf = QVBoxLayout(inside)
        self.shelf.setContentsMargins(0, 0, 0, 0)
        self.shelf.setSpacing(4)
        self.shelf.addStretch()
        area.setWidget(inside)
        layout.addWidget(area, 1)
        self.new = button("New phone", self.on_new, "plus")
        self.tile = button("Arrange windows", self.on_arrange, "layout-grid", "plain")
        self.hide_all = button("Hide or show all", self.toggle_windows, "eye-off", "plain")
        self.hide_all.setToolTip("Ctrl+Alt+B")
        for b in (self.tile, self.hide_all, self.new):
            layout.addWidget(b)
        return shelf

    def build_empty(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(56, 56, 56, 32)
        layout.addWidget(label("Make your first phone", "title"))
        layout.addWidget(label("Each phone has its own apps, accounts and settings.", "quiet"))
        layout.addSpacing(10)
        layout.addLayout(row(button("New phone", self.on_new, "plus", "go"), None))
        layout.addStretch()
        return page

    def build_phone(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 20, 28, 12)
        layout.setSpacing(12)
        self.heading = label("", "title")
        self.about = label("", "quiet")
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(self.heading)
        names.addWidget(self.about)
        self.window_button = button("Open window", self.on_open, "external-link")
        self.stop = button("Stop", self.on_stop, "square")
        self.start = button("Start", self.on_start, "play", "go")
        layout.addLayout(row(names, None, self.window_button, self.stop, self.start))
        self.tabs = Tabs(["Screen", "Controls", "Macros and sync", "Settings"])
        layout.addWidget(self.tabs)
        self.pages = QStackedWidget()
        for page_widget in (self.build_screen(), self.build_controls(),
                            self.build_macros(), self.build_settings()):
            self.pages.addWidget(page_widget)
        self.tabs.changed.connect(self.pages.setCurrentIndex)
        self.tabs.changed.connect(lambda _: self.preview_wanted.set())
        layout.addWidget(self.pages, 1)
        return page

    def build_screen(self):
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(22)
        self.stage = PhoneView((1280, 720), large=True)
        self.stage.start.connect(self.on_start)
        self.stage.touched.connect(self.on_touch)
        layout.addWidget(self.stage, 1)
        side = QWidget()
        side.setFixedWidth(252)
        grid = QGridLayout(side)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(2)
        self.tools = {}
        for i, (name, text, icon, command) in enumerate((
                ("apk", "Install app", "package-plus", self.on_install),
                ("shot", "Screenshot", "camera", self.on_screenshot),
                ("video", "Record", "video", self.on_video),
                ("send", "Send files", "folder-up", self.on_send),
                ("get", "Get files", "folder-down", self.on_get),
                ("gps", "Location", "map-pin", self.on_location),
                ("lock", "Lock", "lock", lambda: self.do(lambda d: d.key(26))),
                ("bell", "Notices", "bell", lambda: self.do(lambda d: d.shell(
                    "cmd", "statusbar", "expand-notifications"))),
                ("rotate", "Rotate", "rotate-ccw", lambda: self.do(
                    lambda d: d.adb("emu", "rotate"))),
                ("shake", "Shake", "vibrate", lambda: self.do(lambda d: d.shake())),
                ("up", "Louder", "volume-2", lambda: self.do(lambda d: d.key(24))),
                ("down", "Quieter", "volume-1", lambda: self.do(lambda d: d.key(25))),
                ("back", "Back", "arrow-left", lambda: self.do(lambda d: d.key(4))),
                ("home", "Home", "house", lambda: self.do(lambda d: d.key(3))),
                ("recent", "Recent", "layers", lambda: self.do(lambda d: d.key(187))))):
            self.tools[name] = tool(text, icon, command)
            grid.addWidget(self.tools[name], i // 3, i % 3)
        grid.setRowStretch(5, 1)
        layout.addWidget(side)
        return page

    def build_controls(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(label("Play with your keyboard, mouse or gamepad", "heading"))
        self.control_text = label("", None, True)
        self.control_text.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(self.control_text)
        self.edit_keys = button("Edit controls", self.on_edit_keys, "gamepad-2", "go")
        self.import_keys = button("Import", self.on_import, "upload")
        self.export_keys = button("Export", self.on_export, "download")
        layout.addLayout(row(self.edit_keys, self.import_keys, self.export_keys, None))
        layout.addSpacing(8)
        layout.addWidget(label(
            f"{inputs.SWITCH_KEY} turns key mapping off, so you can type, and on again.\n"
            "Click the phone's own window before you play.\n\n"
            "Gamepad: choose PadA, PadB and so on as the key of a control. The left "
            "stick moves the Joystick control.", "quiet", True))
        layout.addStretch()
        return page

    def build_macros(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(label("Macros", "heading"))
        layout.addWidget(label("Record what you touch in the phone's window, then play it "
                               "again.", "quiet"))
        self.macros = QListWidget()
        self.macros.setMaximumHeight(170)
        self.macros.itemSelectionChanged.connect(self.refresh)
        layout.addWidget(self.macros)
        self.record = button("Record", self.on_record, "circle")
        self.play_button = button("Play", self.on_play, "play")
        self.delete_macro = button("Delete", self.on_delete_macro, "trash-2", "danger")
        self.loops = combo(["Play once", "2 times", "5 times", "10 times", "50 times",
                            "Until stopped"])
        self.speed = combo(["Half speed", "Normal speed", "1.5x speed", "Double speed"])
        self.speed.setCurrentIndex(1)
        for box in (self.loops, self.speed):
            box.setMinimumWidth(150)
        layout.addLayout(row(self.record, self.play_button, self.loops, self.speed, None,
                             self.delete_macro))
        layout.addSpacing(18)
        layout.addWidget(label("Sync", "heading"))
        layout.addWidget(label("Every other running phone repeats what you touch on this "
                               "one.", "quiet"))
        self.sync_button = button("Start sync", self.on_sync, "users-round")
        layout.addLayout(row(self.sync_button, None))
        layout.addStretch()
        self.fill_macros()
        return page

    def build_settings(self):
        area = QScrollArea()
        area.setWidgetResizable(True)
        page = QWidget()
        area.setWidget(page)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 12, 8)
        layout.setSpacing(12)
        layout.addWidget(label("Performance and screen", "heading"))
        cores = max(1, min(os.cpu_count() or 4, 16))
        self.fields = {
            "screen": combo(list(core.SCREENS), self.save_settings),
            "fps": combo(["30", "60", "90", "120", "144", "240"], self.save_settings),
            "ram": combo(["2048", "3072", "4096", "6144", "8192", "12288"],
                         self.save_settings),
            "cores": combo([str(n) for n in range(1, cores + 1)], self.save_settings),
            "gpu": combo(core.GPUS, self.save_settings)}
        form = QFormLayout()
        form.setHorizontalSpacing(24)
        form.setVerticalSpacing(8)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
        for text, key in (("Screen", "screen"), ("Frames per second", "fps"),
                          ("Memory (MB)", "ram"), ("Processor cores", "cores"),
                          ("Graphics", "gpu")):
            form.addRow(field_label(text), self.fields[key])
        layout.addLayout(form)
        self.cold = QCheckBox("Fresh start next time (fixes most problems)")
        layout.addWidget(self.cold)
        layout.addWidget(label("Changes are used the next time the phone starts.", "quiet"))
        layout.addSpacing(10)
        layout.addWidget(label("Root and phone model", "heading"))
        self.root_text = label("", "quiet", True)
        layout.addWidget(self.root_text)
        self.model = combo(["Default", *rooting.MODELS, "Custom..."], self.on_model)
        self.root = button("Root this phone", self.on_root, "shield")
        layout.addLayout(row(self.root, self.model, None))
        layout.addSpacing(10)
        layout.addWidget(label("This phone", "heading"))
        self.copy = button("Copy settings to new", self.on_copy, "copy")
        self.rename = button("Rename", self.on_rename, "pencil")
        self.erase = button("Erase", self.on_erase, "eraser", "danger")
        self.delete = button("Delete", self.on_delete, "trash-2", "danger")
        layout.addLayout(row(self.rename, self.copy, self.erase, self.delete, None))
        layout.addSpacing(10)
        layout.addWidget(label("This computer", "heading"))
        self.hypervisor = button("Turn on Windows Hypervisor Platform", self.on_hypervisor,
                                 "monitor")
        layout.addLayout(row(self.hypervisor, None))
        layout.addWidget(label("Phones need this Windows feature. Restart the computer "
                               "after turning it on.", "quiet"))
        layout.addStretch()
        return area

    def build_activity(self):
        panel = QFrame()
        panel.setObjectName("activity")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(28, 6, 14, 6)
        layout.setSpacing(6)
        self.latest = label("Ready")
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedWidth(200)
        self.bar.hide()
        self.more = button("Activity", self.toggle_history, "chevron-up", "plain")
        layout.addLayout(row(self.latest, None, self.bar, self.more))
        self.history = QPlainTextEdit()
        self.history.setReadOnly(True)
        self.history.setMaximumBlockCount(1000)
        self.history.setMaximumHeight(0)
        layout.addWidget(self.history)
        self.drawer = QPropertyAnimation(self.history, b"maximumHeight", self)
        self.drawer.setDuration(180)
        self.drawer.setEasingCurve(QEasingCurve.Type.OutCubic)
        return panel

    def toggle_history(self):
        self.drawer.stop()
        self.drawer.setStartValue(self.history.maximumHeight())
        self.drawer.setEndValue(0 if self.history.maximumHeight() else 190)
        self.drawer.start()

    # ---------- the shelf and the state of the buttons ----------

    @property
    def selected(self):
        return [p for p in self.phones if p["name"] in self.names]

    @property
    def phone(self):
        return self.selected[0] if self.selected else None

    @property
    def device(self):
        """The chosen phone, when Android is up."""
        device = self.phone and self.devices.get(self.phone["name"])
        return device if device and device.booted else None

    def fill_shelf(self, select=None):
        for item in self.items.values():
            self.shelf.removeWidget(item)
            item.hide()
            item.deleteLater()
        self.items = {}
        for i, phone in enumerate(self.phones):
            item = ShelfItem(phone)
            item.clicked.connect(self.select)
            item.opened.connect(lambda name: self.on_open())
            self.items[phone["name"]] = item
            self.shelf.insertWidget(i, item)
        known = [p["name"] for p in self.phones]
        self.names = [select] if select else [n for n in self.names if n in known]
        self.names = self.names or known[:1]
        self.show_settings()

    def select(self, name, many=False):
        if not many:
            self.names = [name]
        elif name in self.names:
            self.names = [n for n in self.names if n != name] or [name]
        else:
            self.names = [*self.names, name]
        self.show_settings()
        self.preview_wanted.set()

    def show_settings(self):
        phone = self.phone
        if phone:
            size = phone["width"], phone["height"], phone["dpi"]
            name = next((n for n, s in core.SCREENS.items() if s == size), None)
            self.fields["screen"].setCurrentText(name or "")
            for key in ("fps", "ram", "cores", "gpu"):
                self.fields[key].setCurrentText(str(phone[key]))
            self.show_model(phone)
        self.refresh()

    def state(self, phone):
        device = self.devices.get(phone["name"])
        if device:
            return "on" if device.booted else "starting"
        return "working" if phone["name"] in self.busy_phones else "off"

    def refresh(self):
        chosen, phone, device = self.selected, self.phone, self.device
        ready = core.is_ready() and not self.setup_page.running
        self.views.setCurrentIndex(0 if not ready else 2 if phone else 1)
        booted = [d for d in self.devices.values() if d.booted]
        self.new.setEnabled(ready)
        for b in (self.tile, self.hide_all):
            b.setEnabled(bool(booted))
        for p in self.phones:
            if p["name"] in self.items:
                self.items[p["name"]].show_phone(p, self.state(p), p["name"] in self.names)
        if not phone:
            return
        one = len(chosen) == 1
        state = self.state(phone)
        idle = [p for p in chosen if self.state(p) == "off"]
        on = [p for p in chosen if p["name"] in self.devices
              and p["name"] not in self.busy_phones]
        self.heading.setText(phone["title"] if one else f"{len(chosen)} phones")
        self.about.setText(
            f"{core.android_name(phone['api'])}, {phone['width']} x {phone['height']}"
            + (", rooted" if phone["root"] else "") if one else
            ", ".join(p["title"] for p in chosen))
        self.stage.show_phone((phone["width"], phone["height"]), state,
                              self.images.get(phone["name"]))
        self.start.setVisible(bool(idle) or not on)
        self.start.setEnabled(bool(idle))
        self.stop.setVisible(bool(on))
        self.window_button.setVisible(bool(device))
        for b in self.tools.values():
            b.setEnabled(bool(device))
        recording = bool(device and device.recorder)
        self.tools["video"].setText("Finish" if recording else "Record")
        self.tools["video"].setIcon(theme.icon("circle-stop" if recording else "video",
                                               theme.ROSE if recording else theme.PAPER, 22))
        self.edit_keys.setEnabled(bool(device))
        self.export_keys.setEnabled(bool(phone["keys"]))
        self.control_text.setText(self.describe_controls(phone))
        macro = self.macros.currentRow() >= 0 and bool(self.macros.selectedItems())
        self.record.setEnabled(bool(self.recorder or device))
        self.record.setText("Finish recording" if self.recorder else "Record")
        self.play_button.setEnabled(bool(self.player or (device and macro)))
        self.play_button.setText("Stop playing" if self.player else "Play")
        self.delete_macro.setEnabled(macro)
        self.sync_button.setEnabled(bool(self.sync or (device and len(booted) > 1)))
        self.sync_button.setText("Stop sync" if self.sync else "Start sync")
        free = phone["name"] not in self.busy_phones
        rooted = phone["root"]
        self.root.setText("Remove root" if rooted else "Root this phone")
        self.root.setIcon(theme.icon("shield-off" if rooted else "shield", size=18))
        self.root.setEnabled(bool(one and free and (rooted or device)))
        self.model.setEnabled(bool(one and rooted))
        self.root_text.setText(
            "This phone is rooted, and you can choose the model that apps see." if rooted
            else "Apps with root can change anything in this phone. Choosing a phone model "
                 "needs root." + ("" if device else " Start the phone to root it."))
        self.copy.setEnabled(one)
        self.rename.setEnabled(one)
        self.erase.setEnabled(bool(one and idle))
        self.delete.setEnabled(bool(one and idle))
        self.hypervisor.setEnabled(core.WINDOWS)

    @staticmethod
    def describe_controls(phone):
        if not phone["keys"]:
            return "No controls yet. Start the phone, open your game, then add them."
        kinds = {v: k for k, v in KINDS.items()}
        parts = []
        for c in phone["keys"]:
            key = key_text(c).replace("&", "&amp;").replace("<", "&lt;")
            parts.append(f"<b style='color:{theme.AMBER}'>{key}</b>&nbsp;{kinds[c['type']]}")
        return "&nbsp;&nbsp;&nbsp;&nbsp; ".join(parts)

    def save(self):
        core.save_phones(self.phones)

    # ---------- live pictures ----------

    def preview_loop(self):
        """Keep the picture of the chosen phone fresh, and now and then the others."""
        others = 0
        while not self.closing:
            self.preview_wanted.wait(1.2)
            self.preview_wanted.clear()
            if not self.showing:
                continue
            chosen = self.names[:1]
            devices = [d for n, d in list(self.devices.items()) if n in chosen and d.booted]
            if time.monotonic() > others:
                others = time.monotonic() + 12
                devices += [d for n, d in list(self.devices.items())
                            if n not in chosen and d.booted]
            for device in devices:
                try:
                    image = QImage.fromData(device.screenshot())
                except Exception:
                    continue  # it is closing, or adb is busy; the next round tries again
                if not image.isNull():
                    self.post(lambda d=device, i=image: self.show_picture(d, i))

    def show_picture(self, device, image):
        name = device.phone["name"]
        if self.devices.get(name) is not device:
            return
        self.images[name] = image
        if name in self.items:
            small = image.scaledToHeight(min(image.height(), 200),
                                         Qt.TransformationMode.SmoothTransformation)
            self.items[name].view.set_image(small)
        if self.phone and self.phone["name"] == name:
            self.stage.set_image(image)

    def on_touch(self, x, y, down):
        device = self.device
        engine = device and self.hub.engines.get(device.port)
        if engine:
            engine.post(engine.put, FINGER, x, y, down)
            if not down:
                QTimer.singleShot(250, self.preview_wanted.set)

    # ---------- setup and phones ----------

    def on_setup_finished(self):
        if not self.setup_page.error:
            self.phones = core.load_phones()
            self.fill_shelf()
            self.log("Android is ready. Press Start.")
        self.refresh()

    def on_new(self):
        dialog = PhoneDialog(self, len(self.phones) + 1)
        if dialog.exec():
            self.add_phone(dialog.phone(self.phones))

    def add_phone(self, phone):
        self.phones.append(phone)
        self.fill_shelf(phone["name"])
        self.log(f"Making {phone['title']}")

        def work():
            try:
                core.create_avd(phone, self.report)
            except Exception:
                core.delete_avd(phone)
                self.post(lambda: self.forget(phone))
                raise

        def done(_):
            self.save()  # only now that it exists
            self.log(f"{phone['title']} is ready. Press Start.")
        self.background(work, done, phone)

    def forget(self, phone):
        self.phones.remove(phone)
        self.fill_shelf()

    def on_copy(self):
        title = self.ask("Name of the new phone. Settings and controls are copied; "
                         "apps, files and root are not.")
        if title:
            self.add_phone(core.new_phone(self.phones, title, self.phone))

    def on_rename(self):
        phone = self.phone
        title = self.ask("New name", phone["title"])
        if title:
            phone["title"] = title
            self.save()
            self.refresh()

    def on_delete(self):
        phone = self.phone
        if self.confirm(f"Delete {phone['title']} with all its apps and files? "
                        "This cannot be undone.", "Delete", True):
            self.forget(phone)
            self.save()
            self.background(lambda: core.delete_avd(phone))
            self.log(f"{phone['title']} was deleted.")

    def on_erase(self):
        phone = self.phone
        if self.confirm(f"Erase all apps, accounts and files in {phone['title']}? "
                        "This cannot be undone.", "Erase", True):
            def done(_):
                self.save()
                self.show_settings()
                self.log(f"{phone['title']} was erased.")
            self.background(lambda: core.create_avd(phone, self.report), done, phone)

    def save_settings(self):
        size = core.SCREENS.get(self.fields["screen"].currentText())
        for phone in self.selected:
            if size:
                phone["width"], phone["height"], phone["dpi"] = size
            for key in ("fps", "ram", "cores"):
                phone[key] = int(self.fields[key].currentText())
            phone["gpu"] = self.fields["gpu"].currentText()
        self.save()
        self.refresh()

    def on_hypervisor(self):
        def done(_):
            self.log("Approve the change in Windows, then restart the computer.")
        self.background(core.enable_hypervisor, done)

    # ---------- root and phone model ----------

    def on_root(self):
        phone, device = self.phone, self.device
        if phone["root"]:
            if self.confirm("Remove root and the phone model? Apps and files stay. It is "
                            "used at the next start.", "Remove root"):
                phone.update(root=False, model=None)
                self.save()
                self.show_settings()
            return
        if not self.confirm(
                f"Root {phone['title']} with Magisk {rooting.VERSION}, an open source "
                "tool from GitHub? The phone will restart.\n\nAn app with root can do "
                "anything in this phone. Banking apps and some games refuse rooted phones "
                "or block the account, so use a separate phone for those.",
                "Root this phone"):
            return
        self.log(f"Rooting {phone['title']}")

        def work():
            rooting.root(device)
            device.stop()

        def done(_):
            phone["root"] = True
            self.save()
            self.show_settings()
            self.start_phones([phone], True)
        self.background(work, done, phone)

    def check_root(self, device):
        def show(version):
            self.log(f"Root works ({version}). Open the Magisk app to manage it."
                     if version else
                     "Root did not answer. Press Remove root, then try again.")
        self.background(lambda: rooting.check(device), show)

    def show_model(self, phone):
        model = phone["model"]
        name = "Default" if not model else next(
            (n for n, m in rooting.MODELS.items() if list(m) == list(model)),
            f"{model[0]} {model[2]}")
        if self.model.findText(name) < 0:
            self.model.insertItem(self.model.count() - 1, name)
        self.model.setCurrentText(name)

    def on_model(self):
        phone, name = self.phone, self.model.currentText()
        if name == "Custom...":
            text = self.ask("Brand, model (for example samsung, SM-S928B)")
            brand, _, code = text.partition(",")
            brand, code = rooting.clean(brand), rooting.clean(code)
            if not brand or not code:
                self.show_model(phone)
                if text:
                    self.show_error("Write a brand and a model with a comma between them.")
                return
            phone["model"] = [brand, brand, code]
        elif name == "Default":
            phone["model"] = None
        elif name in rooting.MODELS:
            phone["model"] = list(rooting.MODELS[name])
        self.save()
        self.show_model(phone)
        self.log("The new phone model is used at the next start.")

    # ---------- starting and stopping ----------

    def on_start(self):
        phones = [p for p in self.selected if self.state(p) == "off"]
        cold = self.cold.isChecked()
        self.cold.setChecked(False)
        self.start_phones(phones, cold)

    def start_phones(self, phones, cold):
        used = {d.port for d in self.devices.values()}
        try:
            for phone in phones:
                port = core.pick_port(used)
                used.add(port)
                self.start_phone(phone, port, cold)
        except RuntimeError as e:
            self.show_error(e)

    def start_phone(self, phone, port, cold):
        running = dict(phone)  # a running phone keeps the settings it started with

        def work():
            core.check_virtualization()
            return core.Device.start(running, port, cold, rooting.startup_args(running))

        def done(device):
            phone["applied"] = device.phone["applied"]
            self.save()
            self.devices[phone["name"]] = device
            self.log(f"Starting {phone['title']}. The first start can take a few minutes.")
            threading.Thread(target=wait, args=(device,), daemon=True).start()

        def wait(device):
            try:
                if device.wait_boot():
                    self.post(lambda: self.on_booted(phone, device))
            except OSError as e:
                self.post_log(f"adb could not run: {e}")
        self.background(work, done, phone)

    def on_booted(self, phone, device):
        if self.devices.get(phone["name"]) is not device:
            return
        self.log(f"{phone['title']} is running.")
        if device.phone["root"]:
            self.check_root(device)
        try:
            touch = inputs.Touch(device.size, device.port + 3000)
        except RuntimeError as e:
            self.show_error(e)
        else:
            self.touches[phone["name"]] = touch
            self.hub.engines[device.port] = inputs.KeyEngine(
                touch, device.size, phone["keys"], device.rotation,
                lambda name: self.post(lambda: self.play(device, name, 1, 1)),
                lambda e: self.post_log(f"Touch does not work: {e}"))
        self.preview_wanted.set()
        self.refresh()

    def check_devices(self):
        self.showing = self.isVisible() and not self.isMinimized()
        for device in list(self.devices.values()):
            if device.process.poll() is not None:
                self.on_ended(device)
        if self.closing and not self.devices:
            self.watch.stop()
            self.close()
            QApplication.quit()

    def on_ended(self, device):
        name = device.phone["name"]
        del self.devices[name]
        self.images.pop(name, None)
        if name in self.items:
            self.items[name].view.set_image(None)
        self.hub.remove(device.port)
        touch = self.touches.pop(name, None)
        if self.sync:
            self.stop_sync()
        if self.recorder and self.recorder[0] is device:
            self.recorder[1].stop()
            self.recorder = None
        if self.player and self.player[0] is device:
            self.player[1].stop()
        if touch:
            QTimer.singleShot(1000, touch.close)
        code, title = device.process.returncode, device.phone["title"]
        self.log(f"{title} is closed." if code == 0 else
                 f"{title} stopped with code {code}. "
                 f"Details: {core.BASE / f'emulator-{name}.log'}")
        self.refresh()

    def on_stop(self):
        for phone in self.selected:
            if phone["name"] in self.devices and phone["name"] not in self.busy_phones:
                self.log(f"Closing {phone['title']}")
                self.background(self.devices[phone["name"]].stop, phone=phone)

    def closeEvent(self, event):
        if self.closing:
            event.setAccepted(not self.devices)
            return
        if self.devices:
            event.ignore()
            if self.confirm("Close Androlator and all running phones?", "Close all"):
                self.show_all()
                self.closing = True
                self.hide()
                for device in self.devices.values():
                    threading.Thread(target=device.stop, daemon=True).start()
        elif (self.busy or self.setup_page.running) and not self.confirm(
                "Work is still in progress. Close anyway?", "Close"):
            event.ignore()
        else:
            self.closing = True

    def on_open(self):
        device = self.phone and self.devices.get(self.phone["name"])
        window = device and inputs.phone_windows().get(device.port)
        if window:
            inputs.focus_window(window)

    # ---------- controls ----------

    def on_edit_keys(self):
        phone, device = self.phone, self.device

        def edit(png):
            editor = self.editor = KeyEditor(self, phone, QImage.fromData(png))
            editor.accepted.connect(lambda: self.set_keys(phone, editor.controls))
            editor.open()
        self.background(device.screenshot, edit)

    def set_keys(self, phone, keys):
        phone["keys"] = keys
        self.save()
        device = self.devices.get(phone["name"])
        engine = device and self.hub.engines.get(device.port)
        if engine:
            engine.set_controls(keys)
        self.refresh()

    def on_export(self):
        file, _ = QFileDialog.getSaveFileName(self, "Export controls", "controls.json",
                                              "Controls (*.json)")
        if file:
            Path(file).write_text(json.dumps(self.phone["keys"], indent=1), "utf-8")

    def on_import(self):
        file, _ = QFileDialog.getOpenFileName(self, "Import controls", "",
                                              "Controls (*.json)")
        if not file:
            return
        try:
            keys = check_controls(json.loads(Path(file).read_text("utf-8")))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.show_error("This is not a controls file.")
            return
        self.set_keys(self.phone, keys)

    # ---------- macros and sync ----------

    def fill_macros(self):
        self.macros.clear()
        self.macros.addItems(macro_names())

    def on_record(self):
        if self.recorder:
            _, recorder = self.recorder
            self.recorder = None
            steps = recorder.stop()
            self.refresh()
            if not steps:
                self.log("Nothing was touched, so there is no macro.")
                return
            name = re.sub(r'[<>:"/\\|?*]', "", self.ask("Name of the macro")).strip(" .")
            if name:
                core.MACROS.mkdir(parents=True, exist_ok=True)
                (core.MACROS / f"{name}.json").write_text(json.dumps(steps), "utf-8")
                self.fill_macros()
                self.log(f"The macro {name} was saved.")
            return
        device = self.device

        def begin(recorder):
            self.recorder = device, recorder
            self.log("Recording. Touch the phone, then press Finish recording.")
        self.background(lambda: inputs.MacroRecorder(device), begin)

    def on_play(self):
        if self.player:
            self.player[1].stop()
            return
        self.play(self.device, self.macros.currentItem().text(),
                  (1, 2, 5, 10, 50, 0)[self.loops.currentIndex()],
                  (0.5, 1, 1.5, 2)[self.speed.currentIndex()])

    def play(self, device, name, loops, speed):
        touch = self.touches.get(device.phone["name"])
        if self.player or not touch:
            return
        try:
            steps = inputs.load_macro(core.MACROS / f"{name}.json")
        except (OSError, ValueError):
            self.log(f"The macro {name} was not found.")
            return

        def done(error):
            def show():
                self.player = None
                if error:
                    self.log(f"The macro stopped: {error}")
                self.refresh()
            self.post(show)
        self.player = device, inputs.MacroPlayer(touch, steps, loops, speed, done)
        self.refresh()

    def on_delete_macro(self):
        name = self.macros.currentItem().text()
        if self.confirm(f"Delete the macro {name}?", "Delete", True):
            (core.MACROS / f"{name}.json").unlink(missing_ok=True)
            self.fill_macros()
            self.refresh()

    def on_sync(self):
        if self.sync:
            self.stop_sync()
            return
        device = self.device
        targets = [t for n, t in self.touches.items() if n != device.phone["name"]]

        def begin(sync):
            self.sync = sync
            self.log(f"Phones that follow {device.phone['title']}: {len(targets)}")
        self.background(lambda: inputs.Sync(device, targets), begin)

    def stop_sync(self):
        self.sync.close()
        self.sync = None
        self.log("Sync is off.")
        self.refresh()

    # ---------- tools ----------

    def do(self, action, done=None):
        device = self.device
        if device:
            self.background(lambda: action(device), lambda _: done and self.log(done))

    def on_install(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Choose apps", "",
                                                "Android apps (*.apk *.xapk *.apks *.apkm)")
        devices = [d for p in self.selected
                   if (d := self.devices.get(p["name"])) and d.booted]

        def work(device):
            for file in files:
                self.post_log(f"Installing {Path(file).name} on {device.phone['title']}")
                device.install(file)
            self.post_log(f"Installed on {device.phone['title']}.")
        if files:
            for device in devices:
                self.background(lambda device=device: work(device))

    @staticmethod
    def media_file(kind, extension):
        folder = Path.home() / kind / "Androlator"
        folder.mkdir(parents=True, exist_ok=True)
        return folder / time.strftime(f"%Y-%m-%d_%H-%M-%S.{extension}")

    def on_screenshot(self):
        def work(device):
            file = self.media_file("Pictures", "png")
            file.write_bytes(device.screenshot())
            self.post_log(f"Saved {file}")
        self.do(work)

    def on_video(self):
        device = self.device
        if not device.recorder:
            self.do(lambda d: d.start_recording(), "Recording video, 3 minutes at most.")
            return
        file = self.media_file("Videos", "mp4")
        self.do(lambda d: d.stop_recording(file), f"Saved {file}")

    def on_send(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Choose files to send")
        if files:
            self.do(lambda d: [d.push(f) for f in files],
                    "The files are in Download on the phone.")

    def on_get(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Save the phone's Download folder in")
        if folder:
            self.do(lambda d: d.pull_downloads(folder), f"Saved in {folder}")

    def on_location(self):
        text = self.ask("Latitude, longitude (for example 23.8103, 90.4125)")
        if not text:
            return
        try:
            latitude, longitude = (float(part) for part in text.split(","))
        except ValueError:
            self.show_error("Write two numbers with a comma between them.")
            return
        self.do(lambda d: d.locate(latitude, longitude), "The location was set.")

    def on_arrange(self):
        self.show_all()
        windows = list(inputs.phone_windows().values())
        screen = self.screen()
        room, ratio = screen.availableSize(), screen.devicePixelRatio()
        cells = core.grid(max(len(windows), 1), int(room.width() * ratio),
                          int(room.height() * ratio))
        for window, cell in zip(windows, cells):
            inputs.place_window(window, *cell)

    def show_all(self):
        for window in self.hidden:
            inputs.show_window(window, True)
        self.hidden = []

    def toggle_windows(self):
        """The boss key: hide the phones and this window, or show them again."""
        if self.hidden:
            self.show_all()
            self.showNormal()
            return
        self.hidden = list(inputs.phone_windows().values())
        for window in self.hidden:
            inputs.show_window(window, False)
        if self.hidden:
            self.showMinimized()


class PhoneDialog(QDialog):
    def __init__(self, parent, number):
        super().__init__(parent)
        self.setWindowTitle("New phone")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(14)
        layout.addWidget(label("New phone", "heading"))
        self.name = QLineEdit(f"Phone {number}")
        self.name.selectAll()
        self.android = combo(list(core.ANDROIDS))
        self.size_box = combo(list(core.SCREENS))
        self.size_box.setCurrentText("Landscape 1280 x 720")
        form = QFormLayout()
        form.setHorizontalSpacing(20)
        form.setVerticalSpacing(10)
        form.addRow(field_label("Name"), self.name)
        form.addRow(field_label("Android"), self.android)
        form.addRow(field_label("Screen"), self.size_box)
        layout.addLayout(form)
        self.note = label("", "quiet", True)
        layout.addWidget(self.note)
        self.android.currentTextChanged.connect(self.show_note)
        self.show_note()
        create = button("Create phone", self.accept, "plus", "go")
        create.setDefault(True)
        self.name.textChanged.connect(lambda t: create.setEnabled(bool(t.strip())))
        layout.addLayout(row(None, button("Cancel", self.reject), create))

    def show_note(self):
        name = self.android.currentText()
        there = core.image_dir(core.ANDROIDS[name]).exists()
        self.note.setText("Landscape suits most games." if there else
                          f"{name} is not on this computer yet. It is downloaded first.")

    def phone(self, phones):
        width, height, dpi = core.SCREENS[self.size_box.currentText()]
        return core.new_phone(phones, self.name.text().strip(),
                              api=core.ANDROIDS[self.android.currentText()],
                              width=width, height=height, dpi=dpi,
                              cores=core.default_cores())
