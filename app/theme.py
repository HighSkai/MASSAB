"""MASSAB's look: a black instrument panel. Flat near-black planes cut by 1px
rules and square corners, Segoe UI for everything you read and click, monospace only for data
(the log, timings, numbers you type), tall condensed type only for the name
and the answer, and one light slab for the last answer.

Hierarchy comes from size, weight and space rather than boxes: settings are
grouped lists under plain headings, not cards in a grid.

Motion is springs, the way Apple describes them: a perceptual duration and a
bounce, and a spring that's retargeted mid-flight keeps its velocity. Qt has no
springs, so they're computed here. Bounce is kept small: motion here says what
changed, it isn't decoration. When Windows' animation effects are off,
everything snaps to its place instead.

Qt style sheets can't animate, so the switches, the segmented controls, the
tab underline, the timing bar and page changes are painted or driven here. The
style sheet covers the rest.
"""
import ctypes
import math
import os
import sys
import tempfile

from PySide6.QtCore import (Property, QElapsedTimer, QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer,
                            Signal)
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetrics, QIcon, QImage, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QCheckBox, QFrame, QGraphicsOpacityEffect, QHBoxLayout,
                               QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget)

GROUND = "#0b0b0c"      # the window
PANEL = "#131314"       # grouped settings, the activity log
RAISED = "#1b1b1d"      # hover, the AI's chat replies
RULE = "#232326"
RULE_STRONG = "#3a3a40"
INK = "#ededee"
TEXT2 = "#9b9ba3"
TEXT3 = "#81818a"
ICE = "#a9c8e0"         # focus and small selection details only
SLAB = "#e4ecf2"        # the last answer's slab
SLAB_INK = "#0b0b0c"
SLAB_INK2 = "#46525d"
SLAB_INK3 = "#7a8794"
MINT = "#5ee0a0"
AMBER = "#f5b041"
RED = "#ff5c5c"
FIELD = "#0e0e0f"       # inside text fields
DIM = "#55555c"         # disabled text

LIGHTS = {"green": MINT, "amber": AMBER, "red": RED, "blue": ICE, "gray": DIM}
RADIUS = 2              # styled controls, lists and the slab: square, with the edge just softened
GROUP_RADIUS = 2
TOP_BAR = 44            # the title bar, which holds the tabs, Start and the window buttons
CLOSE_RED = "#c42b1c"   # Windows' own close-button red

BASE = os.path.dirname(os.path.abspath(__file__))
FONT_FILES = ("BigShouldersDisplay.ttf", "MartianMono.ttf")


# --- fonts ---------------------------------------------------------------------

FONTS = {}


def fonts():
    """Each type role as (family, weight). The bundled faces when they load, Windows' own when they don't."""
    if not FONTS:
        for name in FONT_FILES:
            QFontDatabase.addApplicationFont(os.path.join(BASE, "fonts", name))
        have = set(QFontDatabase.families())

        def pick(*options):
            return next((option for option in options if option[0] in have), options[-1])
        FONTS.update(
            text=pick(("Segoe UI Variable Text", 400), ("Segoe UI", 400)),
            strong=pick(("Segoe UI Variable Text Semibold", 400), ("Segoe UI", 600)),
            display=pick(("Big Shoulders Display", 900), ("Segoe UI", 700)),
            title=pick(("Big Shoulders Display", 800), ("Segoe UI", 700)),
            mono=pick(("Martian Mono", 400), ("Cascadia Mono", 400), ("Consolas", 400)),
            mono_strong=pick(("Martian Mono", 500), ("Cascadia Mono", 600), ("Consolas", 700)))
    return FONTS


def font(role="text", pt=10.0, caps=False):
    family, weight = fonts()[role]
    f = QFont(family)
    f.setPointSizeF(pt)
    f.setWeight(QFont.Weight(weight))
    if caps:
        f.setCapitalization(QFont.Capitalization.AllUppercase)
    return f


def css_font(role):
    family, weight = fonts()[role]
    return f'font-family: "{family}"; font-weight: {weight};'


def caps(widget):
    """Draw a widget's text in capitals without changing the text itself. Style sheets keep this."""
    f = widget.font()
    f.setCapitalization(QFont.Capitalization.AllUppercase)
    widget.setFont(f)
    return widget


# --- the style sheet -------------------------------------------------------------
# Type scale, in points: 8.5 captions and tags, 9 hints, 10 body, 11 headings,
# 13 the chat's empty state. Display sizes are for the name and the answer only.

STYLE = """
* { %(text)s font-size: 10pt; color: %(ink)s; }
QWidget#page, QWidget#scrollInner, QStackedWidget, QScrollArea { background: transparent; border: none; }
QLabel { background: transparent; }
QLabel#brand { %(display)s font-size: 17pt; }
QLabel#sectionTitle { %(strong)s font-size: 11pt; }
QLabel#emptyTitle { %(strong)s font-size: 13pt; }
QLabel#secondary { color: %(text2)s; }
QLabel#hint { color: %(text3)s; font-size: 9pt; }
QLabel#data { %(mono)s font-size: 8pt; color: %(text2)s; }
QLabel#statusText { %(strong)s font-size: 9.5pt; color: %(text2)s; }
QLabel#statusText[live="true"] { color: %(ink)s; }
QLabel#barText { font-size: 9pt; color: %(text2)s; }
QFrame#sep { background: %(rule)s; max-height: 1px; min-height: 1px; border: none; }
QFrame#vsep { background: %(rule)s; max-width: 1px; min-width: 1px; border: none; }
QFrame#topBar { background: %(ground)s; border: none; border-bottom: 1px solid %(rule)s; }
QFrame#statusBar { background: %(ground)s; border: none; border-top: 1px solid %(rule)s; }

QFrame#group { background: %(panel)s; border: 1px solid %(rule)s; border-radius: %(group_radius)spx; }
QFrame#slab { background: %(slab)s; border: none; border-radius: %(group_radius)spx; }
QFrame#slab QLabel { color: %(slab_ink)s; }
QFrame#slab QLabel#secondary { color: %(slab_ink2)s; }
QLabel#answer { %(display)s font-size: 40pt; }
QLabel#answer[empty="true"] { color: %(slab_ink3)s; }
QLabel#total { %(title)s font-size: 22pt; }
QLabel#chip { %(strong)s font-size: 8.5pt; color: %(ink)s; padding: 0 7px; min-height: 20px; max-height: 20px;
    border: 1px solid %(rule_strong)s; border-radius: %(radius)spx; }
QFrame#slab QLabel#chip { color: %(slab_ink)s; border-color: %(slab_ink)s; }
QFrame#slab QLabel#chip[tone="good"] { color: %(slab)s; background: %(slab_ink)s; }
QLabel#warning { %(strong)s font-size: 8.5pt; color: #1a1205; padding: 0 7px; min-height: 20px; max-height: 20px;
    border-radius: %(radius)spx; background: %(amber)s; }
QFrame#slab QLabel#warning { color: #1a1205; }

QPushButton { %(strong)s font-size: 9.5pt; color: %(ink)s; padding: 6px 14px; border: 1px solid %(rule_strong)s;
    border-radius: %(radius)spx; background: transparent; }
QPushButton:hover { border-color: %(dim)s; background: %(raised)s; }
QPushButton:pressed { background: #0f0f10; }
QPushButton:focus { border-color: %(ice)s; }
QPushButton:disabled { color: %(dim)s; border-color: %(rule)s; background: transparent; }
QPushButton#primary, QPushButton#go { color: %(ground)s; border: 1px solid %(ink)s; background: %(ink)s; }
QPushButton#primary:hover, QPushButton#go:hover { border-color: white; background: white; }
QPushButton#primary:pressed, QPushButton#go:pressed { border-color: #c9c9cd; background: #c9c9cd; }
QPushButton#primary:focus, QPushButton#go:focus { border-color: %(ice)s; }
QPushButton#primary:disabled, QPushButton#go:disabled { color: #6b6b72; border-color: %(rule)s; background: %(rule)s; }
QPushButton#go { padding: 0 18px; min-width: 64px; }
QPushButton#go[running="true"] { color: %(red)s; border: 1px solid %(red)s; background: transparent; }
QPushButton#go[running="true"]:hover { background: rgba(255, 92, 92, 28); }
QPushButton#small { font-size: 9pt; padding: 4px 10px; }
QPushButton#bar { font-size: 9pt; padding: 2px 9px; }
QPushButton#link { %(text)s font-size: 9pt; color: %(text2)s; padding: 2px 6px; border: 1px solid transparent; }
QPushButton#link:hover { color: %(ink)s; background: %(raised)s; border-color: transparent; }
QPushButton#link:focus { border-color: %(ice)s; }
QPushButton#link[tone="news"] { %(strong)s color: %(ink)s; }
QFrame#slab QPushButton { color: %(slab_ink)s; border: 1px solid %(slab_ink)s; background: transparent; }
QFrame#slab QPushButton:hover { color: %(slab)s; background: %(slab_ink)s; }
QFrame#slab QPushButton:disabled { color: #9aa7b2; border-color: #b9c5cf; background: transparent; }
QPushButton#suggestion { %(text)s font-size: 10pt; color: %(text2)s; padding: 7px 10px; text-align: left;
    border: 1px solid %(rule)s; background: %(panel)s; }
QPushButton#suggestion:hover { color: %(ink)s; background: %(raised)s; border-color: %(rule_strong)s; }
QPushButton#suggestion:focus { border-color: %(ice)s; }

QLineEdit, QComboBox { %(text)s font-size: 9.5pt; }
QSpinBox, QDoubleSpinBox, QLineEdit#data { %(mono)s font-size: 8.5pt; }
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit#chatInput {
    color: %(ink)s; border: 1px solid %(rule_strong)s; border-radius: %(radius)spx; padding: 5px 9px;
    background: %(field)s; selection-background-color: %(ink)s; selection-color: %(ground)s; }
QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover, QComboBox:hover, QPlainTextEdit#chatInput:hover {
    border-color: %(dim)s; }
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit#chatInput:focus {
    border-color: %(ice)s; }
QLineEdit[invalid="true"] { border-color: %(red)s; background: rgba(255, 92, 92, 20); }
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {
    color: %(dim)s; border-color: %(rule)s; background: transparent; }
QComboBox { padding-right: 28px; min-width: 120px; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: center right; width: 26px; border: none; }
QComboBox::down-arrow { image: url(%(down)s); width: 10px; height: 6px; }
QComboBox::down-arrow:disabled, QAbstractSpinBox::down-arrow:disabled { image: url(%(down_dim)s); }
QComboBox QAbstractItemView { %(text)s font-size: 9.5pt; color: %(ink)s; background: #151516;
    border: 1px solid %(rule_strong)s; outline: none; padding: 2px; selection-background-color: %(ink)s;
    selection-color: %(ground)s; }
QSpinBox, QDoubleSpinBox { padding-right: 26px; min-width: 84px; }
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { subcontrol-origin: border; width: 22px; border: none;
    background: transparent; }
QAbstractSpinBox::up-button { subcontrol-position: top right; border-top-right-radius: %(radius)spx; }
QAbstractSpinBox::down-button { subcontrol-position: bottom right; border-bottom-right-radius: %(radius)spx; }
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover { background: %(raised)s; }
QAbstractSpinBox::up-arrow { image: url(%(up)s); width: 8px; height: 5px; }
QAbstractSpinBox::down-arrow { image: url(%(down)s); width: 8px; height: 5px; }
QAbstractSpinBox::up-arrow:disabled { image: url(%(up_dim)s); }
QPlainTextEdit#chatInput { %(text)s font-size: 10pt; padding: 9px 11px; }
QPlainTextEdit#log { %(mono)s font-size: 8pt; color: #c9c9ce; border: none; padding: 0; background: transparent;
    selection-background-color: %(ink)s; selection-color: %(ground)s; }

QSlider { min-height: 20px; }
QSlider::groove:horizontal { height: 2px; background: %(rule_strong)s; }
QSlider::sub-page:horizontal { height: 2px; background: %(ink)s; }
QSlider::handle:horizontal { width: 12px; height: 12px; margin: -5px 0; border-radius: 2px; background: %(ink)s; }
QSlider::handle:horizontal:hover { background: white; }
QSlider::sub-page:horizontal:disabled, QSlider::handle:horizontal:disabled { background: %(dim)s; }

QScrollBar:vertical { background: transparent; width: 8px; margin: 2px; }
QScrollBar::handle:vertical { background: #2c2c30; border-radius: 2px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #45454b; }
QScrollBar[idle="true"]::handle:vertical { background: transparent; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { height: 0; }

QProgressBar { border: none; border-radius: 0; max-height: 3px; min-height: 3px; background: %(rule_strong)s; }
QProgressBar::chunk { background: %(ink)s; }
QProgressBar[low="true"]::chunk { background: %(red)s; }

QFrame#bubbleUser { border: none; border-radius: %(group_radius)spx; background: %(ink)s; }
QFrame#bubbleUser QLabel { color: %(ground)s; }
QFrame#bubbleAi { border: 1px solid %(rule)s; border-radius: %(group_radius)spx; background: %(raised)s; }
QFrame#bubbleError { border: 1px solid %(red)s; border-radius: %(group_radius)spx; background: rgba(255, 92, 92, 20); }
QFrame#bubbleError QLabel { color: #ffb4ac; }

QMenu { background: #151516; border: 1px solid %(rule_strong)s; border-radius: %(radius)spx; padding: 3px; }
QMenu::item { padding: 6px 18px; border-radius: 2px; }
QMenu::item:selected { color: %(ground)s; background: %(ink)s; }
QMenu::item:disabled { color: %(text3)s; }
QMenu::separator { height: 1px; background: %(rule)s; margin: 3px 6px; }
QToolTip { color: %(ink)s; background: #151516; border: 1px solid %(rule_strong)s; padding: 6px 8px; }

QLabel#hudKind { %(mono_strong)s color: %(ground)s; padding: 0 7px; border-radius: 1px; background: %(ink)s; }
QLabel#hudAnswer { %(display)s color: white; }
QLabel#hudSeconds { %(mono)s color: rgba(205, 205, 212, 210); }
QLabel#hudState { %(mono_strong)s color: %(mint)s; }
QLabel#hudState[plain="true"] { color: %(ink)s; }
QLabel#hudFlag { %(mono_strong)s color: %(amber)s; }
"""


def arrow_image(path, up=False, color=TEXT2):
    """A small chevron for drop-downs and spin boxes."""
    image = QImage(20, 12, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(color), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.SquareCap, Qt.PenJoinStyle.MiterJoin))
    p.drawPolyline([QPointF(3, 9), QPointF(10, 3), QPointF(17, 9)] if up else
                   [QPointF(3, 3), QPointF(10, 9), QPointF(17, 3)])
    p.end()
    image.save(path)


def style_sheet():
    """The app's style sheet. Its chevrons are drawn into the temp folder."""
    folder = os.path.join(tempfile.gettempdir(), "massab-theme-3")
    os.makedirs(folder, exist_ok=True)
    paths = {}
    for name, up, color in (("down", False, TEXT2), ("up", True, TEXT2), ("down_dim", False, "#45454b"),
                            ("up_dim", True, "#45454b")):
        paths[name] = os.path.join(folder, f"arrow-{name}.png").replace("\\", "/")
        if not os.path.exists(paths[name]):
            arrow_image(paths[name], up, color)
    return STYLE % {"ground": GROUND, "panel": PANEL, "raised": RAISED, "rule": RULE, "rule_strong": RULE_STRONG,
                    "ink": INK, "text2": TEXT2, "text3": TEXT3, "ice": ICE, "slab": SLAB, "slab_ink": SLAB_INK,
                    "slab_ink2": SLAB_INK2, "slab_ink3": SLAB_INK3, "mint": MINT, "amber": AMBER, "red": RED,
                    "field": FIELD, "dim": DIM, "radius": RADIUS, "group_radius": GROUP_RADIUS,
                    **{role: css_font(role) for role in fonts()}, **paths}


def apply(app):
    """Dark palette, Fusion and the style sheet, so even the parts not styled here match."""
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    palette = QPalette()
    for role, color in ((QPalette.ColorRole.Window, GROUND), (QPalette.ColorRole.WindowText, INK),
                        (QPalette.ColorRole.Base, FIELD), (QPalette.ColorRole.AlternateBase, PANEL),
                        (QPalette.ColorRole.Text, INK), (QPalette.ColorRole.Button, PANEL),
                        (QPalette.ColorRole.ButtonText, INK), (QPalette.ColorRole.Highlight, INK),
                        (QPalette.ColorRole.HighlightedText, GROUND), (QPalette.ColorRole.ToolTipBase, "#151516"),
                        (QPalette.ColorRole.ToolTipText, INK), (QPalette.ColorRole.PlaceholderText, TEXT3),
                        (QPalette.ColorRole.Link, ICE), (QPalette.ColorRole.BrightText, "#ffffff")):
        palette.setColor(role, QColor(color))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(DIM))
    app.setPalette(palette)
    app.setFont(font("text", 10))
    app.setStyleSheet(style_sheet())


def dark_title_bar(window):
    """Windows draws the title bar. Ask it for one in the window's own black."""
    if sys.platform != "win32":
        return
    try:
        dwm = ctypes.windll.dwmapi
        hwnd = ctypes.c_void_p(int(window.winId()))
        for attribute, value in ((20, 1), (35, colorref(GROUND)), (34, colorref(RULE)), (36, colorref(INK))):
            value = ctypes.c_int(value)
            dwm.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value))
    except (AttributeError, OSError):
        pass


def colorref(hex_color):
    color = QColor(hex_color)
    return color.red() | color.green() << 8 | color.blue() << 16


ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def icon_pixmap(size):
    """The logo: the title's first letter, set like the title. app/massab.ico is this too."""
    pixmap = QPixmap(size, size)
    pixmap.fill(QColor(GROUND))
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    f = font("display")
    f.setPixelSize(round(size * 0.86))
    p.setFont(f)
    p.setPen(QColor(INK))
    p.drawText(QRect(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, "M")
    p.end()
    return pixmap


def window_icon():
    """The logo drawn at each size Windows asks for, so the taskbar and Alt+Tab stay sharp."""
    icon = QIcon()
    for size in ICON_SIZES:
        icon.addPixmap(icon_pixmap(size))
    return icon


def use_own_taskbar_icon(app_id="MASSAB.App"):
    """Run under MASSAB's own taskbar identity. Without one, Windows groups the
    window with pythonw.exe and shows Python's icon instead of the M. Call it
    before any window is made. The installer's shortcut carries the same id."""
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
        except (AttributeError, OSError):
            pass


# --- springs -------------------------------------------------------------------------

MOTION = {"mode": "windows"}    # follow Windows' Animation effects; "on" and "off" are for tests


def set_motion(mode):
    MOTION["mode"] = mode


def windows_animates():
    """Whether Windows' "Animation effects" setting is on."""
    if sys.platform == "win32":
        try:
            value = ctypes.c_int(1)
            if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(value), 0):
                return bool(value.value)
        except (AttributeError, OSError):
            pass
    return True


def motion_enabled():
    """False when motion is turned off, so every spring snaps to its end instead."""
    mode = MOTION["mode"]
    return mode == "on" or (mode == "windows" and windows_animates())


def spring_state(x0, v0, duration, bounce, t):
    """Offset from the target and velocity, t seconds after starting at offset x0 with velocity v0.
    Apple's model: stiffness (2 pi / duration)^2, mass 1, damping ratio 1 - bounce."""
    w0 = 2 * math.pi / duration
    zeta = 1 - max(0.0, min(bounce, 0.95))
    if zeta >= 1:
        decay = math.exp(-w0 * t)
        return (x0 + (v0 + w0 * x0) * t) * decay, (v0 - w0 * (v0 + w0 * x0) * t) * decay
    wd = w0 * math.sqrt(1 - zeta * zeta)
    decay = math.exp(-zeta * w0 * t)
    c, s = math.cos(wd * t), math.sin(wd * t)
    x = decay * (x0 * c + (v0 + zeta * w0 * x0) / wd * s)
    v = decay * (v0 * c - (x0 * w0 * w0 + zeta * w0 * v0) / wd * s)
    return x, v


class Spring(QObject):
    """Moves a few numbers toward targets on a spring. Retargeting mid-flight starts
    from where they are, at the speed they're going, so motion never jumps."""

    finished = Signal()

    def __init__(self, apply, duration=0.4, bounce=0.0, epsilon=0.5, parent=None):
        super().__init__(parent)
        self.apply, self.duration, self.bounce, self.epsilon = apply, duration, bounce, epsilon
        self.values = self.velocity = self.target = self.origin = self.v0 = None
        self.clock = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(8)
        self.timer.timeout.connect(self.step)

    def running(self):
        return self.timer.isActive()

    def jump(self, values):
        self.timer.stop()
        self.values, self.target = list(values), list(values)
        self.velocity = [0.0] * len(self.values)
        self.apply(self.values)

    def to(self, target, kick=None):
        """Head for target. kick adds launch velocity, like the flick that ends a gesture."""
        target = list(target)
        if self.values is None or not motion_enabled():
            self.jump(target)
            self.finished.emit()
            return
        self.target = target
        self.origin = [value - goal for value, goal in zip(self.values, target)]
        self.v0 = [v + k for v, k in zip(self.velocity, kick)] if kick else list(self.velocity)
        self.clock.start()
        if not self.timer.isActive():
            self.timer.start()

    def step(self):
        t = self.clock.nsecsElapsed() / 1e9
        values, velocity = [], []
        for x0, v0, goal in zip(self.origin, self.v0, self.target):
            x, v = spring_state(x0, v0, self.duration, self.bounce, t)
            values.append(goal + x)
            velocity.append(v)
        settled = all(abs(value - goal) <= self.epsilon and abs(v) <= self.epsilon * 12
                      for value, goal, v in zip(values, self.target, velocity))
        if settled or t > 4 * self.duration + 1:
            self.timer.stop()
            self.values, self.velocity = list(self.target), [0.0] * len(self.target)
            self.apply(self.values)
            self.finished.emit()
            return
        self.values, self.velocity = values, velocity
        self.apply(values)


# Duration and bounce. Apple calls about 0.15 a small bounce. Controls you flip
# get a touch of it, so they feel physical; things that move on their own (the
# tab underline, page changes) get none.
SWITCH = (0.3, 0.12)
SLIDE = (0.32, 0.0)
PAGE_IN, PAGE_OUT = (0.26, 0.0), (0.14, 0.0)
PAGE_RISE = 8.0     # px a page rises as it comes in


# --- panels and pages --------------------------------------------------------------

class Backdrop(QWidget):
    """The window's ground."""

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(GROUND))


class Sheet(QFrame):
    """A grouped list on a panel with a 1px rule, or the light slab the last answer sits on."""

    def __init__(self, parent=None, padding=18, kind="group"):
        super().__init__(parent, objectName=kind)
        self.padding = padding

    def margins(self):
        return (self.padding,) * 4

    def vbox(self, spacing=10):
        box = QVBoxLayout(self)
        box.setContentsMargins(*self.margins())
        box.setSpacing(spacing)
        return box


def hop(parent, snapshot, rect, page, end, direction):
    """Change pages: the old one fades out fast while the new one fades in and
    rises a few pixels from the side its tab is on. direction is +1 for a later
    tab, -1 for an earlier one."""
    if not motion_enabled():
        return
    ghost = QLabel(parent)
    ghost.setPixmap(snapshot)
    ghost.setGeometry(rect)
    ghost.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    fade = QGraphicsOpacityEffect(ghost)
    ghost.setGraphicsEffect(fade)
    ghost.show()
    ghost.raise_()
    out = Spring(lambda values: fade.setOpacity(max(0.0, min(1.0, values[0]))), *PAGE_OUT, epsilon=0.02,
                 parent=ghost)
    out.jump([1.0])
    out.finished.connect(ghost.deleteLater)
    out.to([0.0])

    old = getattr(page, "_hop", None)
    if old is not None:
        old.timer.stop()
    effect = QGraphicsOpacityEffect(page)
    effect.setOpacity(0.0)
    page.setGraphicsEffect(effect)

    def settle(values):
        page.move(end + QPoint(0, round(values[0])))
        if page.graphicsEffect() is effect:
            effect.setOpacity(max(0.0, min(1.0, values[1])))
    come = Spring(settle, *PAGE_IN, epsilon=0.2, parent=page)
    come.jump([PAGE_RISE * direction, 0.0])
    come.to([0.0, 1.0])
    come.finished.connect(lambda: page.graphicsEffect() is effect and page.setGraphicsEffect(None))
    page._hop = come


# --- controls ------------------------------------------------------------------------

def focus_ring(p, rect):
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(ICE), 1))
    p.drawRect(rect)


class Toggle(QCheckBox):
    """An on/off switch. Behaves exactly like a QCheckBox."""

    def __init__(self, checked=False, parent=None):
        super().__init__(parent)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self._knob = 1.0 if checked else 0.0
        self.spring = Spring(lambda values: self._move(values[0]), *SWITCH, epsilon=0.003, parent=self)
        self.spring.jump([self._knob])
        self.toggled.connect(self._animate)

    def _get_knob(self):
        return self._knob

    def _move(self, value):
        self._knob = float(value)
        self.update()

    knob = Property(float, _get_knob, _move)

    def _animate(self, checked):
        if self.isVisible():
            self.spring.to([1.0 if checked else 0.0])
        else:
            self.spring.jump([1.0 if checked else 0.0])

    def sizeHint(self):
        return QSize(42, 24)

    def minimumSizeHint(self):
        return self.sizeHint()

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        p = QPainter(self)
        if not self.isEnabled():
            p.setOpacity(0.4)
        track = QRectF(2.5, (self.height() - 18) / 2 + 0.5, 36, 17)
        t = self._knob
        on = max(0.0, min(1.0, t))
        p.setPen(QPen(QColor(RULE_STRONG if on < 0.5 else INK), 1))
        p.setBrush(QColor(FIELD))
        p.drawRect(track)
        fill = QColor(INK)
        fill.setAlphaF(on)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawRect(track.adjusted(0.5, 0.5, 0, 0))
        travel = track.width() - 17
        knob = QRectF(track.left() + 3 + t * travel, track.top() + 3, 11, 11)
        p.setBrush(QColor(GROUND) if on >= 0.5 else QColor(TEXT2))
        p.drawRect(knob)
        if self.hasFocus():
            focus_ring(p, track.adjusted(-2, -2, 2, 2))


class Segmented(QWidget):
    """A row of choices in square cells, with a light block that slides to the chosen one.
    Speaks enough of QComboBox's API to be bound like one."""

    currentIndexChanged = Signal(int)
    HEIGHT = 28

    def __init__(self, items=(), parent=None):
        super().__init__(parent)
        self.items = []
        self.index = -1
        self.hover = -1
        self._x = 0.0
        self.spring = Spring(lambda values: self._slide(values[0]), *SWITCH, epsilon=0.003, parent=self)
        self.face = font("strong", 9)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        for text, data in items:
            self.addItem(text, data)

    def _slide(self, value):
        self._x = float(value)
        self.update()

    def addItem(self, text, data=None):
        self.items.append((text, data))
        if self.index < 0:
            self.index = 0
            self.spring.jump([0.0])
        self.updateGeometry()

    def count(self):
        return len(self.items)

    def findData(self, value):
        return next((i for i, (_, data) in enumerate(self.items) if data == value), -1)

    def itemData(self, index):
        return self.items[index][1] if 0 <= index < len(self.items) else None

    def currentIndex(self):
        return self.index

    def currentData(self):
        return self.itemData(self.index)

    def setCurrentIndex(self, index):
        if index == self.index or not 0 <= index < len(self.items):
            return
        self.index = index
        if self.isVisible():
            self.spring.to([float(index)])
        else:
            self.spring.jump([float(index)])
        self.currentIndexChanged.emit(index)

    def segment(self):
        return (self.width() - 4) / max(1, len(self.items))

    def sizeHint(self):
        metrics = QFontMetrics(self.face)
        widest = max((metrics.horizontalAdvance(text) for text, _ in self.items), default=40)
        return QSize(len(self.items) * (widest + 24) + 4, self.HEIGHT)

    def minimumSizeHint(self):
        return self.sizeHint()

    def at(self, x):
        i = int((x - 2) // self.segment())
        return i if 0 <= i < len(self.items) else -1

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setCurrentIndex(self.at(event.position().x()))

    def mouseMoveEvent(self, event):
        hover = self.at(event.position().x())
        if hover != self.hover:
            self.hover = hover
            self.update()

    def leaveEvent(self, event):
        self.hover = -1
        self.update()

    def keyPressEvent(self, event):
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(event.key())
        if step:
            self.setCurrentIndex(self.index + step)
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        if not self.isEnabled():
            p.setOpacity(0.4)
        track = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.setPen(QPen(QColor(RULE_STRONG), 1))
        p.setBrush(QColor(FIELD))
        p.drawRect(track)
        p.setFont(self.face)
        seg = self.segment()
        block = QRectF(2 + self._x * seg, 2, seg, self.height() - 4)
        p.fillRect(block, QColor(INK))
        for i, (text, _) in enumerate(self.items):
            box = QRectF(2 + i * seg, 0, seg, self.height())
            p.setClipRect(box)
            p.setPen(QColor(INK if i == self.hover else TEXT2))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
            # Where the light block covers this cell, its text is dark.
            p.setClipRect(box.intersected(block))
            p.setPen(QColor(GROUND))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
            p.setClipping(False)
        if self.hasFocus():
            focus_ring(p, track.adjusted(-1.5, -1.5, 1.5, 1.5))


class Light(QWidget):
    """A small square status light, with an optional label beside it."""

    def __init__(self, text="", color="gray", parent=None):
        super().__init__(parent)
        self.text, self.color = text, color

    def set(self, text, color):
        self.text, self.color = text, color
        self.setToolTip(text)
        self.updateGeometry()
        self.update()

    def sizeHint(self):
        text = self.fontMetrics().horizontalAdvance(self.text) + 8 if self.text else 0
        return QSize(12 + text, max(14, self.fontMetrics().height()))

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(QRectF(2, self.height() / 2 - 3.5, 7, 7), QColor(LIGHTS.get(self.color, LIGHTS["gray"])))
        if self.text:
            p.setPen(QColor(INK))
            p.drawText(QRectF(16, 0, self.width() - 16, self.height()), Qt.AlignmentFlag.AlignVCenter, self.text)


class TabButton(QPushButton):
    """A tab's name. Its Ctrl shortcut is in the tooltip. The focus ring only
    shows when Tab put it there, not when the window opened or a click did."""

    HEIGHT = TOP_BAR - 1    # the title bar, less its bottom rule

    def __init__(self, name, number, parent=None):
        super().__init__(name, parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setToolTip(f"Ctrl+{number}")
        self.setStyleSheet("QPushButton { border: none; background: transparent; padding: 0; }")
        self.face = font("strong", 10)
        self.keyboard_focus = False

    def sizeHint(self):
        return QSize(QFontMetrics(self.face).horizontalAdvance(self.text()) + 2 * TabBar.PAD, self.HEIGHT)

    def focusInEvent(self, event):
        self.keyboard_focus = event.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason)
        super().focusInEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        lit = self.isChecked() or self.underMouse()
        p.setFont(self.face)
        p.setPen(QColor(INK if lit else TEXT2))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())
        if self.hasFocus() and self.keyboard_focus:
            focus_ring(p, QRectF(self.rect()).adjusted(3.5, 9.5, -3.5, -9.5))


class TabBar(QWidget):
    """The pages' tabs in a row. A short ink line under the chosen one slides to the next."""

    PAD = 11        # px either side of a tab's name; the line spans the name

    def __init__(self, names, parent=None):
        super().__init__(parent)
        box = QHBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        self.line = (0.0, 0.0)
        self.group = QButtonGroup(self)
        for i, name in enumerate(names):
            button = TabButton(name, i + 1)
            self.group.addButton(button, i)
            box.addWidget(button)
        self.group.button(0).setChecked(True)
        self.spring = Spring(self._place, *SLIDE, epsilon=0.3, parent=self)
        self.group.buttonToggled.connect(lambda button, on: on and self.slide(button))

    def _place(self, values):
        self.line = (values[0], values[1])
        self.update()

    def target(self, button=None):
        g = (button or self.group.checkedButton()).geometry()
        return [float(g.x() + self.PAD), float(g.width() - 2 * self.PAD)]

    def slide(self, button):
        if self.isVisible() and self.spring.values is not None:
            self.spring.to(self.target(button))
        else:
            self.spring.jump(self.target(button))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self.spring.running():
            self.spring.jump(self.target())

    def showEvent(self, event):
        super().showEvent(event)
        self.spring.jump(self.target())

    def paintEvent(self, event):
        x, width = self.line
        if width > 0:
            QPainter(self).fillRect(QRectF(x, self.height() - 2, width, 2), QColor(INK))


class CaptionButton(QAbstractButton):
    """Minimize, maximize or close, drawn the way Windows draws its own: 46px
    wide, the full height of the bar, a thin glyph, and red behind close."""

    WIDTH = 46
    TIPS = {"min": "Minimize", "max": "Maximize", "restore": "Restore down", "close": "Close"}

    def __init__(self, kind, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedSize(self.WIDTH, TOP_BAR - 1)
        self.setToolTip(self.TIPS[kind])

    def set_kind(self, kind):
        self.kind = kind
        self.setToolTip(self.TIPS[kind])
        self.update()

    def enterEvent(self, event):
        self.update()

    def leaveEvent(self, event):
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        hot, down = self.underMouse(), self.isDown()
        if self.kind == "close" and (hot or down):
            p.fillRect(self.rect(), QColor("#b42a1c" if down else CLOSE_RED))
        elif hot or down:
            p.fillRect(self.rect(), QColor(RULE_STRONG if down else RAISED))
        p.setPen(QPen(QColor("white" if self.kind == "close" and hot else INK), 1))
        cx, cy = self.width() // 2, self.height() // 2
        if self.kind == "min":
            p.drawLine(cx - 5, cy, cx + 5, cy)
        elif self.kind == "max":
            p.drawRect(cx - 5, cy - 5, 10, 10)
        elif self.kind == "restore":
            p.drawRect(cx - 5, cy - 3, 8, 8)
            p.drawPolyline([QPointF(cx - 3, cy - 3), QPointF(cx - 3, cy - 5), QPointF(cx + 5, cy - 5),
                            QPointF(cx + 5, cy + 3), QPointF(cx + 3, cy + 3)])
        else:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.drawLine(QPointF(cx - 5, cy - 5), QPointF(cx + 5, cy + 5))
            p.drawLine(QPointF(cx + 5, cy - 5), QPointF(cx - 5, cy + 5))


class PipelineBar(QWidget):
    """Where an answer's time went: reading the screen, the AI, and pasting, as one
    proportional bar. Drawn for the light answer slab."""

    STAGES = (("Detect", "#8a99a6"), ("AI", "#3f6482"), ("Paste", SLAB_INK))

    def __init__(self, parent=None):
        super().__init__(parent)
        self.times = None
        self.summary = ""
        self._grow = 1.0
        self.spring = Spring(lambda values: self._set_grow(values[0]), 0.5, 0.0, epsilon=0.002, parent=self)
        self.spring.jump([1.0])
        self.face = font("mono", 7.5)
        self.setMinimumHeight(34)

    def _set_grow(self, value):
        self._grow = max(0.0, value)
        self.update()

    def set_times(self, read, ai, paste):
        self.times = (max(0.0, read), max(0.0, ai), max(0.0, paste))
        self.summary = "   ".join(f"{name} {t:.2f} s" for (name, _), t in zip(self.STAGES, self.times))
        self.setToolTip(self.summary)
        if self.isVisible():
            self.spring.jump([0.0])
            self.spring.to([1.0])
        else:
            self.spring.jump([1.0])

    def clear(self):
        self.times, self.summary = None, ""
        self.update()

    def sizeHint(self):
        return QSize(320, 34)

    def paintEvent(self, event):
        if not self.times:
            return
        p = QPainter(self)
        bar = QRectF(0, 3, self.width(), 5)
        p.fillRect(bar, QColor("#cdd7df"))
        shown = [(color, t) for (_, color), t in zip(self.STAGES, self.times) if t > 0]
        total = sum(t for _, t in shown) or 1.0
        gap = 2
        room = bar.width() - gap * (len(shown) - 1)
        x = bar.left()
        for color, t in shown:
            width = room * t / total * self._grow
            if width >= 1:
                p.fillRect(QRectF(x, bar.top(), width, bar.height()), QColor(color))
            x += width + gap * self._grow

        p.setFont(self.face)
        metrics = QFontMetrics(self.face)
        x, y = 0.0, bar.bottom() + 8
        for (name, color), t in zip(self.STAGES, self.times):
            p.fillRect(QRectF(x, y + metrics.height() / 2 - 3, 6, 6), QColor(color))
            text = f"{name} {t:.2f} s"
            p.setPen(QColor(SLAB_INK2))
            p.drawText(QRectF(x + 11, y, metrics.horizontalAdvance(text) + 4, metrics.height()),
                       Qt.AlignmentFlag.AlignVCenter, text)
            x += 11 + metrics.horizontalAdvance(text) + 18


def separator(vertical=False):
    line = QFrame(objectName="vsep" if vertical else "sep")
    line.setFrameShape(QFrame.Shape.NoFrame)
    return line


def label(text, name=None, wrap=False, upper=False):
    widget = QLabel(text)
    if name:
        widget.setObjectName(name)
    widget.setWordWrap(wrap)
    if upper:
        caps(widget)
    return widget
