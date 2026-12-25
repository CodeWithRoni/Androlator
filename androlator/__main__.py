"""Start Androlator. The installer also uses this program to download Android."""
import argparse
import sys


def main():
    parser = argparse.ArgumentParser(prog="Androlator")
    parser.add_argument("--install", action="store_true",
                        help="only download Android, as the installer does")
    parser.add_argument("--api", type=int, action="append", choices=(34, 35))
    parser.add_argument("--root-tools", action="store_true")
    parser.add_argument("--remove-data", action="store_true",
                        help="delete all phones and downloads")
    parser.add_argument("--self-test", action="store_true",
                        help="open the window for a moment, then close it")
    options = parser.parse_args()

    from . import core
    if options.remove_data:
        core.remove_data()
        return 0

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from .ui import theme
    if core.WINDOWS:
        import ctypes
        # Gives the taskbar our own icon instead of Python's.
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Androlator")
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Androlator")
    theme.apply(app)
    if options.install:
        from .ui.setup import SetupWindow
        window = SetupWindow(options.api or [35], options.root_tools)
        return 0 if window.exec() else 1
    from .ui.main_window import MainWindow
    window = MainWindow()
    window.show()
    if options.self_test:
        QTimer.singleShot(3000, window.close)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
