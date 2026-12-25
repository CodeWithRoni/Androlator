"""Uses every part of the window with stand-ins for Google's tools."""
import hashlib
import io
import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest

if sys.platform == "win32":
    pytest.skip("the stand-in tools are shell scripts", allow_module_level=True)

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from androlator import core, inputs, rooting
from androlator.ui import main_window, theme
from androlator.ui.key_editor import check_controls

FAKE = f'exec "{sys.executable}" "{Path(__file__).with_name("fake_android.py")}"'
SDKMANAGER = f"""#!/bin/bash
S="${{1#--sdk_root=}}"; shift
for p in "$@"; do case "$p" in
--licenses) read a;;
emulator) mkdir -p "$S/emulator" "$S/platform-tools"
echo "[====      ] 40% Downloading emulator.zip"
printf '#!/bin/bash\\n{FAKE} emulator "$@"\\n' > "$S/emulator/emulator"
printf '#!/bin/bash\\n{FAKE} adb "$@"\\n' > "$S/platform-tools/adb"
chmod +x "$S/emulator/emulator" "$S/platform-tools/adb";;
system-images*) [ -n "$NO_IMAGE" ] && exit 1
mkdir -p "$S/${{p//;//}}"; cp "$FAKE_RAMDISK" "$S/${{p//;//}}/ramdisk.img";;
esac; done"""
AVDMANAGER = """#!/bin/bash
mkdir -p "$ANDROID_AVD_HOME/$5.avd"; touch "$ANDROID_AVD_HOME/$5.ini"
printf 'hw.device.name = pixel_6\\nPlayStore.enabled = no\\n' \
> "$ANDROID_AVD_HOME/$5.avd/config.ini" """


class Response(io.BytesIO):
    def __init__(self, data):
        super().__init__(data)
        self.headers = {"Content-Length": len(data)}


@pytest.fixture
def app(tmp_path, monkeypatch):
    pack = io.BytesIO()
    with zipfile.ZipFile(pack, "w") as z:
        z.writestr("cmdline-tools/bin/sdkmanager", SDKMANAGER)
        z.writestr("cmdline-tools/bin/avdmanager", AVDMANAGER)
    sha = hashlib.sha1(pack.getvalue()).hexdigest()
    index = f"""<r><remotePackage path="cmdline-tools;latest"><archives><archive>
      <complete><checksum>{sha}</checksum><url>tools.zip</url></complete>
      <host-os>linux</host-os></archive></archives></remotePackage></r>""".encode()
    real = core.open_url
    monkeypatch.setattr(core, "open_url", lambda url: (
        Response(index) if url == core.REPO_XML else
        Response(pack.getvalue()) if url.endswith("tools.zip") else real(url)))
    monkeypatch.setattr(core, "ensure_space", lambda: core.BASE.mkdir(exist_ok=True))

    import gzip
    ramdisk = tmp_path / "ramdisk.img"
    ramdisk.write_bytes(gzip.compress(rooting.cpio("init", b"stock init")))
    screen = QImage(1280, 720, QImage.Format.Format_RGB32)
    screen.fill(QColor("#2f6f5e"))
    painter = QPainter(screen)
    painter.setBrush(QColor("#e8d9a0"))
    painter.drawEllipse(QPointF(1120, 550), 70, 70)
    painter.setBrush(QColor(255, 255, 255, 60))
    painter.drawEllipse(QPointF(210, 540), 120, 120)
    painter.end()
    screen.save(str(tmp_path / "screen.png"))
    monkeypatch.setenv("FAKE_RAMDISK", str(ramdisk))
    monkeypatch.setenv("FAKE_SCREEN", str(tmp_path / "screen.png"))
    qt = QApplication.instance() or QApplication([])
    theme.apply(qt)
    return App(qt, monkeypatch, tmp_path)


class App:
    def __init__(self, qt, patch, folder):
        self.qt, self.patch, self.folder, self.errors = qt, patch, folder, []
        w = self.w = main_window.MainWindow()
        patch.setattr(w, "confirm", lambda *a, **k: True)
        patch.setattr(w, "show_error", lambda e: self.errors.append(str(e)))
        self.answer("")
        w.show()

    def answer(self, text):
        self.patch.setattr(self.w, "ask", lambda *a: text)

    def until(self, test, seconds=30):
        end = time.time() + seconds
        while not test():
            assert time.time() < end, (self.errors, self.w.history.toPlainText())
            self.qt.processEvents()
            time.sleep(.005)

    def wait(self, seconds):
        end = time.time() + seconds
        self.until(lambda: time.time() > end)

    def idle(self):
        self.until(lambda: not self.w.busy)

    def click(self, button, wait=True):
        assert button.isEnabled(), button.text()
        button.click()
        if wait:
            self.idle()

    def picture(self, name):
        folder = os.environ.get("SCREENSHOTS")
        if folder:
            self.wait(.4)
            self.w.grab().save(f"{folder}/{name}.png")

    def touches(self, phone="droid1", after=0):
        port = self.w.devices[phone].port
        lines = (core.AVD_HOME / f"touch-{port}").read_text().splitlines()
        return [json.loads(line) for line in lines[after:]]

    def during(self, action, seconds=.25, phone="droid1"):
        before = len(self.touches(phone))
        action()
        self.wait(seconds)
        return self.touches(phone, before)

    def start_args(self, phone="droid1"):
        return (core.AVD_HOME / f"args-{self.w.devices[phone].port}").read_text()


def test_everything(app):
    w = app.w
    setup = w.setup_page
    assert w.views.currentIndex() == 0 and not setup.go.isEnabled()
    app.picture("setup")
    setup.accept.setChecked(True)
    setup.root_tools.setChecked(False)
    setup.go.click()
    app.until(lambda: not setup.running)
    assert not setup.error and setup.bar.value() == 1000
    assert [p["title"] for p in w.phones] == ["Phone 1"] and w.views.currentIndex() == 2

    # A failed download leaves no half-made phone behind.
    app.patch.setenv("NO_IMAGE", "1")
    w.add_phone(core.new_phone(w.phones, "Broken", api=34))
    app.idle()
    assert app.errors.pop() and len(w.phones) == 1
    app.patch.delenv("NO_IMAGE")
    app.answer("Second account")
    app.click(w.copy)
    assert [p["name"] for p in w.phones] == ["droid1", "droid2"] == \
        [p["name"] for p in core.load_phones()]

    w.select("droid1")
    w.select("droid2", many=True)
    app.patch.setenv("NO_ACCEL", "1")
    app.click(w.start)
    assert "VT-x" in app.errors[0] and len(app.errors) == 2
    app.errors.clear()
    app.patch.delenv("NO_ACCEL")
    app.click(w.start)
    app.until(lambda: len(w.touches) == 2)
    ini = (core.AVD_HOME / "droid1.avd" / "config.ini").read_text()
    assert "pixel_6" not in ini and "PlayStore.enabled=true" in ini
    w.select("droid1")
    app.until(lambda: len(w.images) == 2)
    app.picture("screen")

    controls(app)
    macros(app)
    tools(app)
    root(app)
    lifecycle(app)
    assert not app.errors, app.errors


def controls(app):
    w = app.w
    # Touching the picture touches the phone.
    stage = w.stage
    point = stage.screen_rect().center().toPoint()
    sent = app.during(lambda: QTest.mouseClick(stage, Qt.MouseButton.LeftButton, pos=point))
    assert [t[0] for t in sent] == [50, 50] and [t[3] for t in sent] == [1024, 0]
    assert abs(sent[0][1] - 640) < 4 and abs(sent[0][2] - 360) < 4

    w.tabs.select(1)
    app.click(w.edit_keys)
    editor = w.editor

    def add(kind, x, y, key=None):
        editor.kind.setCurrentText(kind)
        editor.on_press(x, y)
        if key:
            editor.assign(key)
    add("Joystick", .164, .75)
    add("Tap", .875, .763, "Space")
    add("Rapid fire", .7, .7, "J")
    add("Swipe", .5, .5, "Up")
    add("Mouse aim", .6, .4)
    add("Tap", .8, .5, "MouseLeft")
    add("Tap", .2, .2)
    editor.on_save()
    assert editor.isVisible() and "no key" in editor.hint.text()
    editor.on_remove(.2, .2)
    if os.environ.get("SCREENSHOTS"):
        app.wait(.3)
        editor.grab().save(os.environ["SCREENSHOTS"] + "/editor.png")
    editor.on_save()
    keys = w.phone["keys"]
    assert len(keys) == 6 and check_controls(keys) == keys
    app.picture("controls")

    hub, port = w.hub, w.device.port
    hub.focus = lambda: port
    assert app.during(lambda: (hub.key("Space", True), hub.key("Space", True),
                               hub.key("Space", False))) == \
        [[2, 1120, 549, 1024], [2, 1120, 549, 0]]
    moved = app.during(lambda: (hub.key("W", True), hub.key("D", True),
                                hub.key("W", False), hub.key("D", False)))
    assert moved[0][1:3] == [209, 540] and moved[1][2] == 453 and moved[-1][3] == 0
    assert len(app.during(lambda: hub.key("J", True), .5)) > 6
    app.during(lambda: hub.key("J", False))
    assert app.during(lambda: None) == []
    swipe = app.during(lambda: (hub.key("Up", True), hub.key("Up", False)), .5)
    assert swipe[-1][3] == 0 and swipe[0][2] - swipe[-1][2] > 150
    assert not hub.key("Q", True)
    assert hub.key("`", True) and hub.aiming == port
    hub.key("`", False)
    aim = app.during(lambda: ([hub.mouse_move(20, 0) for _ in range(30)],
                              hub.key("MouseLeft", True), hub.key("MouseLeft", False)))
    assert any(t[0] == 5 and not t[3] for t in aim) and any(t[0] == 6 for t in aim)
    hub.focus = lambda: None  # another window: everything is let go
    assert app.during(lambda: hub.mouse_move(5, 5))[-1][3] == 0 and hub.aiming is None
    assert not hub.key("Space", True)
    hub.focus = lambda: port
    assert hub.key("F12", True) and not hub.key("Space", True)
    assert hub.key("F12", True) and hub.enabled


def macros(app):
    w = app.w
    w.tabs.select(2)
    app.click(w.record)
    app.wait(1)
    app.answer("daily/run")
    app.click(w.record)
    steps = inputs.load_macro(core.MACROS / "dailyrun.json")
    assert len(steps) == 3 and steps[-1][1][0][3] is False
    w.macros.setCurrentRow(0)
    w.loops.setCurrentIndex(1)
    before = len(app.touches())
    app.click(w.play_button)
    app.until(lambda: not w.player)
    played = app.touches(after=before)
    assert len(played) == 6 and played[0] == [200, 640, 180, 1024]
    w.loops.setCurrentIndex(5)
    app.click(w.play_button)
    app.wait(.3)
    app.picture("macros")
    app.click(w.play_button)
    app.until(lambda: not w.player)
    assert app.touches()[-1][3] == 0
    copied = app.during(lambda: app.click(w.sync_button), 1, "droid2")
    assert len(copied) == 3 and w.sync
    app.click(w.sync_button)


def tools(app):
    w = app.w
    w.tabs.select(0)
    bundle = app.folder / "game.xapk"
    with zipfile.ZipFile(bundle, "w") as z:
        for name in ("base.apk", "split.apk", "Android/obb/com.g/main.12.com.g.obb"):
            z.writestr(name, "x")
    dialogs = main_window.QFileDialog
    app.patch.setattr(dialogs, "getOpenFileNames",
                      lambda *a: ([str(bundle), "/x/bad.apk"], ""))
    app.patch.setattr(dialogs, "getExistingDirectory", lambda *a: str(app.folder))
    app.click(w.tools["apk"])
    assert "INSTALL_FAILED" in app.errors.pop()
    app.answer("23.8, 90.4")
    for name in ("shot", "gps", "rotate", "shake", "up", "back", "video"):
        app.click(w.tools[name])
    assert w.tools["video"].text() == "Finish"
    app.click(w.tools["video"])
    app.click(w.tools["get"])
    log = (core.AVD_HOME / f"adb-{w.device.port}").read_text()
    for text in ("install-multiple -r", "/sdcard/Android/obb/com.g/main.12.com.g.obb",
                 "emu geo fix 90.4 23.8", "pull /sdcard/androlator.mp4"):
        assert text in log
    assert list(Path(os.environ["HOME"], "Pictures/Androlator").glob("*.png"))


def root(app):
    w, phone = app.w, app.w.phones[0]
    w.tabs.select(3)
    app.click(w.root)
    app.until(lambda: "Root works" in w.history.toPlainText() or app.errors, 60)
    app.idle()
    assert not app.errors and phone["root"], app.errors
    assert "androlator-rooted.img" in app.start_args()
    w.model.setCurrentText("Xiaomi 14")
    w.on_model()
    app.picture("settings")
    app.click(w.stop)
    app.until(lambda: "droid1" not in w.devices)
    app.click(w.start)
    app.until(lambda: "droid1" in w.touches)
    app.idle()
    assert "androlator-model.img" in app.start_args()
    assert "-no-snapshot-load" in app.start_args()
    app.answer("Acme$(rm), X-1")
    w.model.setCurrentText("Custom...")
    w.on_model()
    assert phone["model"] == ["Acme(rm)", "Acme(rm)", "X-1"]
    copy = core.new_phone(w.phones, "z", phone)
    assert not copy["root"] and copy["model"] is None
    app.click(w.root)
    assert not phone["root"] and phone["model"] is None and not w.model.isEnabled()


def lifecycle(app):
    w = app.w
    w.select("droid2")
    app.click(w.stop)
    app.until(lambda: "droid2" not in w.devices)
    w.fields["ram"].setCurrentText("2048")
    w.save_settings()
    app.click(w.start)
    app.until(lambda: "droid2" in w.touches)
    assert "-memory 2048" in app.start_args("droid2")
    assert "-no-snapshot-load" in app.start_args("droid2")
    app.click(w.stop)
    app.until(lambda: "droid2" not in w.devices)
    app.click(w.start)
    app.until(lambda: "droid2" in w.touches)
    assert "-no-snapshot-load" not in app.start_args("droid2")
    app.click(w.stop)
    app.until(lambda: "droid2" not in w.devices)
    app.click(w.erase)
    app.click(w.delete)
    app.idle()
    assert len(core.load_phones()) == 1 and not (core.AVD_HOME / "droid2.ini").exists()
    w.close()
    app.until(lambda: not w.devices and not w.isVisible())
    assert subprocess.run([sys.executable, "-m", "androlator", "--remove-data"]
                          ).returncode == 0
    assert not core.BASE.exists()
