"""The page that downloads Android. The installer shows it as a window of its own."""
import threading

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QCheckBox, QDialog, QProgressBar, QVBoxLayout, QWidget

from .. import core
from .widgets import Bridge, button, label, row


class SetupPage(QWidget):
    finished = Signal()

    def __init__(self):
        super().__init__()
        self.bridge = Bridge()
        self.running = False
        self.error = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self.title = label("Get Android on this computer", "title", True)
        self.text = label("Androlator uses Google's Android Emulator. It is downloaded "
                          "once, and needs internet and about "
                          f"{core.MIN_FREE_GB} GB of free space.", "quiet", True)
        layout.addWidget(self.title)
        layout.addWidget(self.text)
        layout.addSpacing(8)
        self.choices = QWidget()
        inner = QVBoxLayout(self.choices)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(12)
        self.apis = {}
        for name, api in core.ANDROIDS.items():
            box = QCheckBox(name + (", best for most games" if api == 35 else
                                    ", for apps that need the older version"))
            box.setChecked(api == 35)
            self.apis[api] = box
            inner.addWidget(box)
        self.root_tools = QCheckBox("Root tools (Magisk), to root phones later")
        self.root_tools.setChecked(True)
        inner.addWidget(self.root_tools)
        self.accept = QCheckBox("I accept the Android SDK license terms")
        self.accept.toggled.connect(lambda _: self.refresh())
        link = label(f'<a style="color:#ffb82e" href="{core.LICENSE_URL}">Read the terms</a>')
        link.setOpenExternalLinks(True)
        inner.addLayout(row(self.accept, link, None, spacing=14))
        layout.addWidget(self.choices)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.hide()
        self.step = label("", None, True)
        self.step.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.bar)
        layout.addWidget(self.step)
        self.go = button("Download and install", self.begin, "download", "go")
        layout.addSpacing(6)
        layout.addLayout(row(self.go, None))
        layout.addStretch()
        self.refresh()

    def refresh(self):
        self.go.setEnabled(not self.running and self.accept.isChecked())

    def begin(self):
        apis = [api for api, box in self.apis.items() if box.isChecked()]
        if not apis:
            self.step.setText("Choose at least one Android version.")
            return
        self.run(apis, self.root_tools.isChecked())

    def run(self, apis, root_tools):
        self.running, self.error = True, None
        self.choices.hide()
        self.bar.show()
        self.refresh()
        self.title.setText("Downloading Android")
        self.text.setText("This can take a while. You can keep using your computer.")

        def report(text, fraction):
            self.bridge.call.emit(lambda: self.report(text, fraction))

        def work():
            error = None
            try:
                core.install(report, apis, root_tools, first_phone=True)
            except Exception as e:  # shown on the page
                error = e
            self.bridge.call.emit(lambda: self.done(error))
        threading.Thread(target=work, daemon=True).start()

    def report(self, text, fraction):
        self.bar.setValue(int(fraction * 1000))
        self.step.setText(f"{text}  {fraction:.0%}")

    def done(self, error):
        self.running, self.error = False, error
        if error:
            self.title.setText("The download stopped")
            self.text.setText("Check your internet and free space, then try again. "
                              "Finished parts are kept.")
            self.step.setText(str(error))
            self.go.setText("Try again")
            self.accept.setChecked(True)
            self.choices.show()
        self.refresh()
        self.finished.emit()


class SetupWindow(QDialog):
    """Shown by the installer, where the choices were already made."""

    def __init__(self, apis, root_tools):
        super().__init__()
        self.setWindowTitle("Androlator setup")
        self.setFixedWidth(560)
        self.setMinimumHeight(300)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        self.page = SetupPage()
        for api, box in self.page.apis.items():
            box.setChecked(api in apis)
        self.page.root_tools.setChecked(root_tools)
        self.page.accept.setChecked(True)
        self.page.finished.connect(self.on_finished)
        layout.addWidget(self.page)
        self.later = button("Finish later in Androlator", self.reject, kind="plain")
        self.later.hide()
        layout.addLayout(row(None, self.later))
        self.page.run(apis, root_tools)

    def on_finished(self):
        if self.page.error:
            self.later.show()
        else:
            self.accept()

    def reject(self):
        super().reject()  # what was downloaded so far is kept
