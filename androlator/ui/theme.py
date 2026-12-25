"""Colors, fonts, icons and the style sheet."""
from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from .. import ASSETS

NIGHT = "#151829"     # window
DUSK = "#1d2138"      # shelf and panels
SLATE = "#292e4b"     # controls
EDGE = "#3a4066"      # borders and hover
PAPER = "#eef0fb"     # text
HAZE = "#a3a9cc"      # quiet text
AMBER = "#ffb82e"     # the one action color
MINT = "#5fe3bb"      # running
ROSE = "#ff7d8f"      # destructive

STYLE = f"""
* {{ font-family: "Figtree", "Segoe UI", "Nirmala UI"; font-size: 14px; color: {PAPER}; }}
QMainWindow, QDialog, QMessageBox, QInputDialog {{ background: {NIGHT}; }}
QToolTip {{ background: {SLATE}; border: 1px solid {EDGE}; padding: 4px 8px; }}
QLabel {{ background: transparent; }}
QLabel[role="title"] {{ font-family: "Bricolage Grotesque"; font-size: 28px; font-weight: 700; }}
QLabel[role="heading"] {{ font-family: "Bricolage Grotesque"; font-size: 19px; font-weight: 700; }}
QLabel[role="quiet"] {{ color: {HAZE}; }}
QLabel[role="problem"] {{ color: {ROSE}; }}
#shelf, #activity {{ background: {DUSK}; }}
#brand {{ font-family: "Bricolage Grotesque"; font-size: 21px; font-weight: 700; }}

QPushButton {{ background: {SLATE}; border: 1px solid transparent; border-radius: 8px;
  padding: 9px 16px; font-weight: 700; }}
QPushButton:hover {{ background: {EDGE}; }}
QPushButton:pressed {{ background: {DUSK}; }}
QPushButton:focus {{ border-color: {AMBER}; }}
QPushButton:disabled {{ color: #646b92; background: {DUSK}; }}
QPushButton[kind="go"] {{ background: {AMBER}; color: #241800; }}
QPushButton[kind="go"]:hover {{ background: #ffcb66; }}
QPushButton[kind="go"]:focus {{ border-color: {PAPER}; }}
QPushButton[kind="go"]:disabled {{ background: {DUSK}; color: #646b92; }}
QPushButton[kind="danger"] {{ color: {ROSE}; }}
QPushButton[kind="danger"]:disabled {{ color: #646b92; }}
QPushButton[kind="plain"] {{ background: transparent; font-weight: 400; text-align: left; }}
QPushButton[kind="plain"]:hover {{ background: {SLATE}; }}
QPushButton[kind="tab"] {{ background: transparent; color: {HAZE}; border: none;
  border-radius: 0; padding: 10px 2px; margin-right: 22px; }}
QPushButton[kind="tab"]:hover, QPushButton[kind="tab"]:checked,
QPushButton[kind="tab"]:focus {{ color: {PAPER}; }}
QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 10px;
  padding: 10px 4px 8px 4px; color: {PAPER}; }}
QToolButton:hover {{ background: {SLATE}; }}
QToolButton:pressed {{ background: {EDGE}; }}
QToolButton:focus {{ border-color: {AMBER}; }}
QToolButton:disabled {{ color: #646b92; }}

QComboBox, QLineEdit {{ background: {SLATE}; border: 1px solid {EDGE}; border-radius: 8px;
  padding: 8px 12px; selection-background-color: {AMBER}; selection-color: #241800; }}
QComboBox:focus, QLineEdit:focus {{ border-color: {AMBER}; }}
QComboBox:disabled {{ color: #646b92; background: {DUSK}; }}
QComboBox::drop-down {{ border: none; width: 30px; }}
QComboBox::down-arrow {{ image: url("ARROW"); width: 14px; height: 14px; }}
QComboBox QAbstractItemView {{ background: {SLATE}; border: 1px solid {EDGE};
  selection-background-color: {EDGE}; outline: none; padding: 4px; }}
QCheckBox {{ spacing: 10px; background: transparent; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px;
  border: 1px solid #6b73a3; background: {SLATE}; }}
QCheckBox::indicator:checked {{ background: {AMBER}; border-color: {AMBER};
  image: url("CHECK"); }}
QCheckBox:focus {{ color: {AMBER}; }}
QListWidget, QPlainTextEdit {{ background: {DUSK}; border: none; border-radius: 10px;
  padding: 6px; outline: none; }}
QListWidget::item {{ padding: 9px 10px; border-radius: 6px; }}
QListWidget::item:selected {{ background: {EDGE}; color: {PAPER}; }}
QProgressBar {{ background: {SLATE}; border: none; border-radius: 4px; height: 8px; }}
QProgressBar::chunk {{ background: {AMBER}; border-radius: 4px; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {EDGE}; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
  background: none; height: 0; }}
"""


@lru_cache(maxsize=None)
def pixmap(name, color=PAPER, size=20):
    svg = (ASSETS / "icons" / f"{name}.svg").read_text("utf-8")
    renderer = QSvgRenderer(QByteArray(svg.replace("currentColor", color).encode()))
    picture = QPixmap(size * 3, size * 3)  # sharp on any screen
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    renderer.render(painter, QRectF(picture.rect()))
    painter.end()
    picture.setDevicePixelRatio(3)
    return picture


def icon(name, color=PAPER, size=20):
    result = QIcon(pixmap(name, color, size))
    result.addPixmap(pixmap(name, "#646b92", size), QIcon.Mode.Disabled)
    return result


def apply(app):
    app.setStyle("Fusion")
    for file in sorted((ASSETS / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(file))
    app.setFont(QFont("Figtree", 10))
    palette = app.palette()
    for role, color in ((palette.ColorRole.Window, NIGHT), (palette.ColorRole.Base, SLATE),
                        (palette.ColorRole.Text, PAPER), (palette.ColorRole.WindowText, PAPER),
                        (palette.ColorRole.PlaceholderText, HAZE)):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    style = STYLE
    for key, name in (("ARROW", "ui-arrow"), ("CHECK", "ui-check")):
        style = style.replace(key, (ASSETS / "icons" / f"{name}.svg").as_posix())
    app.setStyleSheet(style)
    app.setWindowIcon(QIcon(str(ASSETS / "androlator.png")))
