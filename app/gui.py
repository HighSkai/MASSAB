"""MASSAB's window, the in-game overlay that shows each result in a corner of
the screen, and the capture outline drawn around the part of the screen it reads.

Usage:
    python gui.py

Codes and riddles are both detected the whole time. Pasting goes to the
window in front, so nothing here may take focus during play: the in-game
overlay and the capture outline can't be clicked or focused.
"""
import html
import json
import os
import sys
import threading
import time

import cv2  # noqa: F401 (loaded before Qt, as it always has been)
import numpy as np  # noqa: F401
from PySide6.QtCore import QEvent, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFontMetrics, QGuiApplication, QKeySequence, QShortcut, QTextDocument
from PySide6.QtWidgets import (QAbstractButton, QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QHBoxLayout,
                               QLabel, QLineEdit, QMainWindow, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea,
                               QSizePolicy, QSpinBox, QStackedWidget, QVBoxLayout, QWidget)

import chat
import frame
import keystore
import lookup
import setup_ai
import today
import updater
from codereader import frames_from_screen
from engine import CODE_FPS, RIDDLE_FPS, Engine, Options
from lookup import WEB_SEARCHES
from overlay import (PASSIVE_FLAGS, AreaOverlay, AreaPicker, AreaPreview, capture_area, keep_out_of_capture,
                     monitor_rects, screen_for)
from paths import DATA_DIR, INSTALLED
from riddle import FACTS_PATH, gpu_memory
from setup_ai import DEFAULT_MODEL, MODELS, ai_installed
from shortcut import ensure_shortcut
from theme import (TEXT3, TOP_BAR, Backdrop, CaptionButton, Light, PipelineBar, Segmented, Sheet, TabBar, Toggle, apply,
                   caps, dark_title_bar, hop, label, separator, use_own_taskbar_icon, window_icon)
from version import VERSION

SETTINGS_PATH = os.path.join(DATA_DIR, "settings.json")
PAGES = ("Home", "Chat", "Capture", "Settings")
OUTLINE_WHEN = {"never": "Never", "watching": "While running", "always": "Always"}
HUD_CORNERS = ("bottom left", "bottom right", "bottom center", "top left", "top right")
HUD_SIZES = {"small": 9, "normal": 11, "large": 14}
HUD_SIZE_NAMES = {"small": "Small", "normal": "Medium", "large": "Large"}
HUD_HEIGHTS = {"small": 30, "normal": 36, "large": 44}
HUD_CHIPS = {"small": (8, 17), "normal": (8, 20), "large": (10, 24)}     # the CODE/RIDDLE chip's (pt, height)
HUD_OPACITY = 85
OUTLINE_COLOR, OUTLINE_WIDTH, OUTLINE_OPACITY = "#ffffff", 2, 90
MODEL_NAMES = {"4b": "4B", "2b": "2B"}
SEARCH_NAMES = {"off": "None", "tavily": "Tavily", "brave": "Brave"}
UPDATE_MODES = {"auto": "Automatic", "notify": "Notify", "off": "Off"}
FIELD_WIDTH = 140
SCROLL_GUTTER = 8       # every page keeps room for a scroll bar, so content lines up from tab to tab
CONTENT_WIDTH = 640     # settings stay in one readable column, however wide the window
WINDOW_SIZE, WINDOW_MIN = (800, 540), (700, 460)
UPDATE_FIRST_MS = 8000              # after opening, so the check never slows the start
UPDATE_EVERY_MS = 6 * 3600 * 1000
DEFAULTS = {
    "words": 3, "end_gap": 6.0, "paste": True, "key_delay_ms": 15, "sound": False,
    "monitor": 1, "region": "", "model": DEFAULT_MODEL, "ai_autoload": True,
    "hud": True, "hud_corner": "bottom left", "hud_size": "normal",
    "overlay": "never", "overlay_reads": True,
    "on_top": False, "auto_start": False,
    # Off until you turn it on: MASSAB is local unless you say otherwise.
    "online": False, "web_search": "off",
    # Asks GitHub for the newest release; nothing about you goes with it.
    "updates": "auto",
}
CHOICES = {"model": tuple(MODELS), "overlay": tuple(OUTLINE_WHEN), "hud_corner": HUD_CORNERS,
           "hud_size": tuple(HUD_SIZES), "web_search": tuple(WEB_SEARCHES), "updates": tuple(UPDATE_MODES)}
ONLINE_TIP = ("Sends only the riddle text to the game's Roblox page, its wiki and the search provider you choose. "
              "Nothing from your screen is sent.")
UPDATES_TIP = "MASSAB asks GitHub for the latest version. Nothing about you or your PC is sent."
SUGGESTIONS = ("What rarities are there?", "When did Steal a Brainrot come out?", "How do I protect my base?")
LOW_VRAM_MIB = 500
VRAM_CHECK_MS = 3000
LOG_LINES = 1000
ANSWER_PT = (40, 14)    # the last result's biggest and smallest size


def load_settings(path=SETTINGS_PATH):
    """Saved settings over the defaults. Anything broken or unknown just means the default."""
    settings = dict(DEFAULTS)
    try:
        with open(path, encoding="utf-8") as f:
            saved = json.load(f)
        for key, value in saved.items():
            default = DEFAULTS.get(key)
            if key not in DEFAULTS or isinstance(value, bool) != isinstance(default, bool):
                continue
            if isinstance(default, (int, float)) and isinstance(value, (int, float)):
                settings[key] = type(default)(value)
            elif isinstance(value, type(default)):
                settings[key] = value
    except (OSError, ValueError, AttributeError):
        pass
    for key, allowed in CHOICES.items():
        if settings[key] not in allowed:
            settings[key] = DEFAULTS[key]
    # The area used to be typed in; one that doesn't parse means the default.
    try:
        parse_region(settings["region"])
    except ValueError:
        settings["region"] = ""
    return settings


def save_settings(settings, path=SETTINGS_PATH):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2)


def parse_region(text):
    """"x,y,w,h" as a tuple, None if blank. Raises ValueError if it's neither."""
    if not text.strip():
        return None
    region = tuple(int(value) for value in text.split(","))
    if len(region) != 4 or region[2] <= 0 or region[3] <= 0:
        raise ValueError(text)
    return region


def was_pasted(note):
    return "and pasted" in note


def note_text(note):
    """"  (copied and pasted)" -> "Copied and pasted"."""
    note = note.strip().strip("()")
    return note[:1].upper() + note[1:]


class Hud(QWidget):
    """The in-game overlay: the latest result in a corner of the screen. It can't
    be clicked and never takes focus."""

    MARGIN = 16

    def __init__(self):
        super().__init__(None, PASSIVE_FLAGS)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.frame = QFrame(objectName="hud")
        row = QHBoxLayout(self.frame)
        row.setContentsMargins(7, 0, 14, 0)
        row.setSpacing(10)
        self.kind = caps(QLabel(objectName="hudKind", visible=False))
        self.answer = QLabel("Ready", objectName="hudAnswer")
        self.seconds = QLabel(objectName="hudSeconds")
        self.state = caps(QLabel(objectName="hudState"))
        self.flag = caps(QLabel("guess", objectName="hudFlag", visible=False))
        for widget in (self.kind, self.answer, self.seconds, self.state, self.flag):
            row.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.frame)
        self.corner, self.target = "bottom left", None
        self.set_look("bottom left", "normal")

    def showEvent(self, event):
        super().showEvent(event)
        keep_out_of_capture(self)
        self.place()

    def set_look(self, corner, size, screen=None):
        """Where it sits and how big its text is."""
        self.corner, self.target = corner, screen
        a = HUD_OPACITY / 100
        pt, height = HUD_SIZES[size], HUD_HEIGHTS[size]
        chip_pt, chip_h = HUD_CHIPS[size]
        self.frame.setFixedHeight(height)
        self.frame.setStyleSheet(
            f"QFrame#hud {{ border-radius: 2px; border: 1px solid rgba(255, 255, 255, {round(46 * a)});"
            f" background: rgba(11, 11, 12, {round(255 * a)}); }}"
            f" QFrame#hud QLabel {{ font-size: {pt - 1}pt; }}"
            f" QFrame#hud QLabel#hudAnswer {{ font-size: {round(pt * 1.5)}pt; }}"
            f" QFrame#hud QLabel#hudKind {{ font-size: {chip_pt}pt; min-height: {chip_h}px; max-height: {chip_h}px; }}")
        self.place()

    def place(self):
        self.adjustSize()
        area = (self.target or QApplication.primaryScreen()).availableGeometry()
        vertical, _, horizontal = self.corner.partition(" ")
        x = {"left": area.left() + self.MARGIN, "right": area.right() - self.width() - self.MARGIN,
             "center": area.center().x() - self.width() // 2}[horizontal]
        y = area.top() + self.MARGIN if vertical == "top" else area.bottom() - self.height() - self.MARGIN
        self.move(x, y)

    def show_result(self, text, kind="", seconds="", state="", guess=False):
        """kind is CODE or RIDDLE, for the chip in front. state is how the result got
        to the game; a guess is flagged beside it, so a pasted guess still says pasted."""
        self.kind.setText(kind)
        self.kind.setVisible(bool(kind))
        self.answer.setText(text)
        self.seconds.setText(seconds)
        self.state.setText(state)
        self.state.setProperty("plain", state in ("copied", "partial"))
        self.state.style().polish(self.state)
        self.flag.setVisible(guess)
        self.place()


class ChatInput(QPlainTextEdit):
    """Enter sends, Shift+Enter starts a new line."""

    submitted = Signal()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.submitted.emit()
            return
        super().keyPressEvent(event)


class Panel(QMainWindow):
    """The main window. Engine and chat events arrive on other threads, so
    they cross to the window's thread through a signal."""

    relay = Signal(str, object)

    def __init__(self, settings, settings_path=SETTINGS_PATH):
        super().__init__()
        self.settings = settings
        self.settings_path = settings_path
        self.worker = None
        self.watching = False
        self.ai_state = "off"
        self.picker = None
        self.monitors = self.find_monitors()
        self.chat_history = []
        self.chat_job = 0
        self.chat_cancel = threading.Event()
        self.chat_bubble = None     # the reply coming in, if one is
        self.chat_partial = ""
        self.chat_stop_reason = ""
        self.chat_pinned = True
        self.bubbles = []
        self.lock_notes = []
        self.release = None         # a newer release, once one's been found
        self.update_state = "idle"  # idle, checking, latest, failed, available, downloading, ready
        self.update_note = ""
        self.update_path = None     # the downloaded setup
        self.update_started = False
        self.update_checked = ""
        self.update_progress = 0
        # The title bar is MASSAB's own on Windows (see frame.py), and Windows' everywhere else.
        self.own_title_bar = frame.supported()
        self.setWindowTitle("MASSAB")
        self.setWindowIcon(window_icon())
        frame.prepare(self)

        self.engine = Engine(self.options(), self.from_engine)
        self.relay.connect(self.on_event)
        self.hud = Hud()
        self.overlay = AreaOverlay()

        self.build()
        # Clicking a button shouldn't leave a focus ring on it; Tab still reaches every control.
        for button in self.findChildren(QAbstractButton):
            if not isinstance(button, (QCheckBox, CaptionButton)):
                button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.resize(*WINDOW_SIZE)
        self.setMinimumSize(*WINDOW_MIN)
        self.show_ai("off")
        self.show_watching(False)
        self.show_update()
        self.style_hud()

        app = QGuiApplication.instance()
        app.screenAdded.connect(self.screens_changed)
        app.screenRemoved.connect(self.screens_changed)
        self.vram_timer = QTimer(self, interval=VRAM_CHECK_MS, timeout=self.check_vram)
        self.vram_timer.start()
        self.check_vram()
        self.update_timer = QTimer(self, interval=UPDATE_EVERY_MS, timeout=lambda: self.check_updates(manual=False))

    def showEvent(self, event):
        super().showEvent(event)
        if QGuiApplication.platformName() == "windows":
            # Every time: Qt makes a new native window when the flags change (Always on top).
            frame.restyle(self)
            dark_title_bar(self)

    def nativeEvent(self, kind, message):
        if self.own_title_bar:
            handled, result = frame.handle(self, message, self.is_title_bar)
            if handled:
                return True, result
        return False, 0

    def is_title_bar(self, point):
        """Is this point bar to drag the window by: the bar's background, the name or the status?"""
        if point.y() >= self.top_bar.height():
            return False
        child = self.childAt(point)
        return child is None or child in self.drag_parts

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and self.own_title_bar:
            self.max_button.set_kind("restore" if self.isMaximized() else "max")

    def toggle_maximized(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def options(self):
        s = self.settings
        # Frames come at the riddle rate, and the code reader only gets as many
        # as it's tuned for.
        return Options(words=s["words"], end_gap=s["end_gap"], no_paste=not s["paste"],
                       key_delay=s["key_delay_ms"] / 1000, model=s["model"],
                       code_step=round(RIDDLE_FPS / CODE_FPS), show_reads=self.wants_reads(),
                       online=s["online"], web_search=s["web_search"])

    def wants_reads(self):
        return self.settings["overlay"] != "never" and self.settings["overlay_reads"]

    def from_engine(self, kind, now, **fields):
        """Runs on the engine's threads. A riddle needs the AI's only slot, so it
        cuts a chat reply off right here, without a trip through the window."""
        if kind == "riddle":
            self.stop_chat("a riddle appeared")
        self.relay.emit(kind, fields)

    # --- building the window --------------------------------------------------

    def build(self):
        """The title bar with the tabs, Start and the window buttons, the page
        under it, and a status bar for the AI and updates."""
        root = Backdrop()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self.build_top_bar())
        body = QVBoxLayout()
        body.setContentsMargins(20, 16, 20 - SCROLL_GUTTER, 12)
        self.stack = QStackedWidget()
        for build in (self.build_home, self.build_chat, self.build_capture_page, self.build_settings_page):
            self.stack.addWidget(build())
        body.addWidget(self.stack)
        outer.addLayout(body, 1)
        outer.addWidget(self.build_status_bar())
        self.setCentralWidget(root)
        for i in range(len(PAGES)):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, activated=lambda i=i: self.show_page(i))

    def build_top_bar(self):
        bar = QFrame(objectName="topBar")
        bar.setFixedHeight(TOP_BAR)
        row = QHBoxLayout(bar)
        row.setContentsMargins(16, 0, 0 if self.own_title_bar else 14, 0)
        row.setSpacing(0)
        brand = label("MASSAB", "brand")
        row.addWidget(brand, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addSpacing(16)
        self.tabs = TabBar(PAGES)
        self.nav = self.tabs.group
        self.nav.idClicked.connect(self.show_page)
        row.addWidget(self.tabs, 0, Qt.AlignmentFlag.AlignBottom)
        row.addStretch()
        self.status_light = Light()
        self.status_label = label("", "statusText")
        row.addWidget(self.status_light, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addSpacing(2)
        row.addWidget(self.status_label, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addSpacing(12)
        self.start_button = QPushButton("Start", objectName="go")
        self.start_button.setFixedHeight(28)
        self.start_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_button.setToolTip("Detect codes and riddles on screen")
        self.start_button.clicked.connect(self.toggle_watching)
        row.addWidget(self.start_button, 0, Qt.AlignmentFlag.AlignVCenter)
        if self.own_title_bar:
            row.addSpacing(10)
            self.min_button = CaptionButton("min")
            self.min_button.clicked.connect(self.showMinimized)
            self.max_button = CaptionButton("max")
            self.max_button.clicked.connect(self.toggle_maximized)
            close = CaptionButton("close")
            close.clicked.connect(self.close)
            for button in (self.min_button, self.max_button, close):
                row.addWidget(button, 0, Qt.AlignmentFlag.AlignTop)
        self.top_bar = bar
        # Dragging any of these moves the window, the way a title bar does.
        self.drag_parts = {bar, brand, self.tabs, self.status_light, self.status_label}
        return bar

    def build_status_bar(self):
        """The AI's state, the video memory it shares with the game, and the version and updates."""
        bar = QFrame(objectName="statusBar")
        bar.setFixedHeight(30)
        row = QHBoxLayout(bar)
        row.setContentsMargins(14, 0, 6, 0)
        row.setSpacing(8)
        self.ai_light = Light()
        self.ai_label = label("", "barText")
        ai = QHBoxLayout()
        ai.setSpacing(2)
        ai.addWidget(self.ai_light)
        ai.addWidget(self.ai_label)
        row.addLayout(ai)
        self.ai_button = QPushButton(objectName="bar")
        self.ai_button.clicked.connect(self.toggle_ai)
        row.addWidget(self.ai_button)
        row.addSpacing(12)
        self.vram_label = label("VRAM", "barText")
        row.addWidget(self.vram_label)
        self.vram_bar = QProgressBar(textVisible=False)
        self.vram_bar.setFixedWidth(72)
        row.addWidget(self.vram_bar, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch()
        self.update_button = QPushButton(objectName="link")
        self.update_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_button.clicked.connect(self.update_clicked)
        row.addWidget(self.update_button)
        return bar

    def show_page(self, index):
        self.nav.button(index).setChecked(True)
        current = self.stack.currentIndex()
        if index != current and self.isVisible():
            # Later tabs rise from below, earlier ones settle from above, so every page keeps its place.
            snapshot = self.stack.currentWidget().grab()
            self.stack.setCurrentIndex(index)
            hop(self.stack, snapshot, self.stack.contentsRect(), self.stack.currentWidget(),
                self.stack.contentsRect().topLeft(), 1 if index > current else -1)
        else:
            self.stack.setCurrentIndex(index)
        if PAGES[index] == "Chat":
            self.chat_input.setFocus()

    # The pages.

    def page(self, scroll=False):
        """A page, and the layout to fill it with. Long pages scroll, in one
        column no wider than CONTENT_WIDTH, centered in the window."""
        page = QWidget(objectName="page")
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0 if scroll else SCROLL_GUTTER, 0)
        box.setSpacing(0)
        if not scroll:
            return page, box
        area = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # Always there, and invisible when there's nothing to scroll, so the column never jumps sideways.
        area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        bar = area.verticalScrollBar()
        bar.rangeChanged.connect(lambda low, high, bar=bar: (bar.setProperty("idle", high <= low),
                                                             bar.style().polish(bar)))
        area.viewport().setAutoFillBackground(False)
        inner = QWidget(objectName="scrollInner")
        center = QHBoxLayout(inner)
        center.setContentsMargins(0, 0, 6, 0)
        column = QWidget(objectName="scrollInner")
        column.setMaximumWidth(CONTENT_WIDTH)
        content = QVBoxLayout(column)
        content.setContentsMargins(0, 0, 0, 10)
        content.setSpacing(24)
        center.addStretch(1)
        center.addWidget(column, 100)
        center.addStretch(1)
        area.setWidget(inner)
        box.addWidget(area)
        page.scroll = area
        return page, content

    def section(self, title, hint=None):
        """A heading, a line under it if it needs one, and a grouped list of rows.
        Returns (the section, the list's layout)."""
        section = QWidget()
        box = QVBoxLayout(section)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addWidget(label(title, "sectionTitle"))
        if hint:
            box.addSpacing(2)
            box.addWidget(label(hint, "hint", wrap=True))
        box.addSpacing(8)
        group = Sheet(padding=0)
        rows = group.vbox(0)
        box.addWidget(group)
        return section, rows

    def lock_note(self):
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(label("Stop MASSAB to change these settings", "warning"))
        row.addStretch()
        holder.hide()
        self.lock_notes.append(holder)
        return holder

    def setting_row(self, title, widget, hint=None, tip=None, pad=14):
        """A label on the left and its control on the right. A tip shows on hover;
        a hint is for the few things worth saying out loud, and can be a label
        that changes."""
        row = QWidget()
        row.setMinimumHeight(46)
        line = QHBoxLayout(row)
        line.setContentsMargins(pad, 8, pad, 8)
        line.setSpacing(16)
        text = QVBoxLayout()
        text.setSpacing(2)
        name = label(title)
        text.addWidget(name)
        if isinstance(hint, QLabel):
            text.addWidget(hint)
        elif hint:
            text.addWidget(label(hint, "hint", wrap=True))
        line.addLayout(text, 1)
        line.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
        if tip:
            name.setToolTip(tip)
            widget.setToolTip(tip)
        return row

    def add_rows(self, box, rows):
        for i, row in enumerate(rows):
            if i:
                box.addWidget(separator())
            box.addWidget(row)

    def build_home(self):
        page, box = self.page()
        slab = Sheet(padding=18, kind="slab")
        c = slab.vbox(0)
        top = QHBoxLayout()
        top.setSpacing(12)
        self.answer_label = label("No results", "answer")
        self.answer_label.setProperty("empty", True)
        self.answer_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.answer_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        top.addWidget(self.answer_label, 1)
        self.copy_button = QPushButton("Copy", objectName="small", enabled=False)
        self.copy_button.setToolTip("Copy to clipboard")
        self.copy_button.clicked.connect(self.copy_answer)
        top.addWidget(self.copy_button, 0, Qt.AlignmentFlag.AlignTop)
        c.addLayout(top)
        self.detail_label = label("Press Start, then select the code box in Roblox.", "secondary", wrap=True)
        self.detail_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        c.addWidget(self.detail_label)

        self.meta_row = QWidget()
        meta = QHBoxLayout(self.meta_row)
        meta.setContentsMargins(0, 12, 0, 0)
        meta.setSpacing(6)
        self.kind_label = label("", "chip")
        self.paste_label = label("", "chip")
        self.paste_label.hide()
        self.guess_label = label("", "warning")
        self.guess_label.hide()
        # Answered from something found online; hover for what and where.
        self.live_label = label("Online", "chip")
        self.live_label.hide()
        self.total_label = label("", "total")
        self.total_label.setToolTip("Time from detection to paste")
        meta.addWidget(self.kind_label, 0, Qt.AlignmentFlag.AlignBottom)
        meta.addWidget(self.paste_label, 0, Qt.AlignmentFlag.AlignBottom)
        meta.addWidget(self.guess_label, 0, Qt.AlignmentFlag.AlignBottom)
        meta.addWidget(self.live_label, 0, Qt.AlignmentFlag.AlignBottom)
        meta.addStretch()
        meta.addWidget(self.total_label, 0, Qt.AlignmentFlag.AlignBottom)
        self.meta_row.hide()
        c.addWidget(self.meta_row)
        self.pipeline = PipelineBar()
        self.pipeline.hide()
        c.addSpacing(8)
        c.addWidget(self.pipeline)
        box.addWidget(slab)
        box.addSpacing(16)

        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.addWidget(label("Activity", "sectionTitle"))
        head.addStretch()
        clear = QPushButton("Clear", objectName="link")
        clear.setCursor(Qt.CursorShape.PointingHandCursor)
        head.addWidget(clear)
        box.addLayout(head)
        box.addSpacing(6)
        log = Sheet(padding=12)
        self.log_view = QPlainTextEdit(readOnly=True, maximumBlockCount=LOG_LINES, objectName="log")
        self.log_view.setPlaceholderText("Codes and answers appear here.")
        clear.clicked.connect(self.log_view.clear)
        log.vbox(0).addWidget(self.log_view)
        box.addWidget(log, 1)
        return page

    def build_chat(self):
        page, box = self.page()
        top = QHBoxLayout()
        top.addStretch()
        new = QPushButton("New chat", objectName="small")
        new.clicked.connect(self.new_chat)
        top.addWidget(new)
        box.addLayout(top)
        box.addSpacing(10)

        self.chat_banner = Sheet(kind="group")
        banner = QHBoxLayout(self.chat_banner)
        banner.setContentsMargins(14, 9, 9, 9)
        banner.setSpacing(12)
        self.chat_banner_text = label("", "secondary", wrap=True)
        banner.addWidget(self.chat_banner_text, 1)
        self.chat_load_button = QPushButton("Turn on", objectName="primary")
        self.chat_load_button.clicked.connect(self.toggle_ai)
        banner.addWidget(self.chat_load_button)
        box.addWidget(self.chat_banner)

        self.chat_scroll = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        self.chat_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.chat_scroll.viewport().setAutoFillBackground(False)
        inner = QWidget(objectName="scrollInner")
        self.chat_list = QVBoxLayout(inner)
        self.chat_list.setContentsMargins(0, 12, 8, 12)
        self.chat_list.setSpacing(10)
        self.chat_empty = self.build_chat_empty()
        self.chat_list.addWidget(self.chat_empty)
        self.chat_list.addStretch()
        self.chat_scroll.setWidget(inner)
        bar = self.chat_scroll.verticalScrollBar()
        bar.valueChanged.connect(lambda value: setattr(self, "chat_pinned", value >= bar.maximum() - 40))
        bar.rangeChanged.connect(lambda low, high: self.chat_pinned and bar.setValue(high))
        box.addWidget(self.chat_scroll, 1)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.chat_input = ChatInput(objectName="chatInput")
        self.chat_input.setPlaceholderText("Ask a question")
        self.chat_input.setFixedHeight(42)
        self.chat_input.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # Enter waits for a reply to finish; only the button stops one.
        self.chat_input.submitted.connect(lambda: self.chat_bubble is None and self.send_chat())
        self.send_button = QPushButton("Send", objectName="primary")
        self.send_button.setFixedSize(80, 42)
        self.send_button.clicked.connect(lambda: self.send_chat())
        row.addWidget(self.chat_input, 1)
        row.addWidget(self.send_button)
        box.addLayout(row)
        return page

    def build_chat_empty(self):
        """What the chat shows before anything's been asked: what it is, and a few things to try."""
        empty = QWidget()
        box = QVBoxLayout(empty)
        box.setContentsMargins(0, 8, 0, 10)
        box.setSpacing(0)
        title = label("Ask about Steal a Brainrot", "emptyTitle")
        hint = label("Answers come from the AI on this PC. A riddle on screen stops the reply.", "secondary",
                     wrap=True)
        for text in (title, hint):
            text.setContentsMargins(11, 0, 0, 0)    # in line with the suggestions' text
        box.addWidget(title)
        box.addSpacing(3)
        box.addWidget(hint)
        box.addSpacing(14)
        for i, text in enumerate(SUGGESTIONS):
            button = QPushButton(text, objectName="suggestion")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, text=text: self.send_chat(text))
            if i:
                box.addSpacing(6)
            box.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)
        return empty

    def build_capture_page(self):
        page, box = self.page(scroll=True)
        box.addWidget(self.lock_note())

        section, rows = self.section("Capture area")
        holder = QWidget()
        line = QHBoxLayout(holder)
        line.setContentsMargins(14, 14, 14, 14)
        line.setSpacing(18)
        self.preview = AreaPreview()
        self.preview.setFixedSize(200, 120)
        line.addWidget(self.preview, 0, Qt.AlignmentFlag.AlignTop)
        right = QVBoxLayout()
        right.setSpacing(0)
        self.monitor_edit = QComboBox()
        self.fill_monitors()
        self.monitor_edit.currentIndexChanged.connect(
            lambda i: self.monitor_edit.itemData(i) is not None and self.set("monitor", self.monitor_edit.itemData(i)))
        self.monitor_edit.setFixedWidth(FIELD_WIDTH + 50)
        monitor_row = self.setting_row("Monitor", self.monitor_edit, pad=0)
        monitor_row.setMinimumHeight(0)
        right.addWidget(monitor_row)
        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 10, 0, 0)
        buttons.setSpacing(8)
        select = QPushButton("Select area", objectName="primary")
        select.setToolTip("Drag over the part of the screen to capture")
        select.clicked.connect(self.pick_area)
        top = QPushButton("Top half")
        top.setToolTip("The default")
        top.clicked.connect(lambda: self.use_area(""))
        whole = QPushButton("Full screen")
        whole.clicked.connect(self.use_whole_monitor)
        for button in (select, top, whole):
            button.setFixedHeight(30)
            buttons.addWidget(button)
        buttons.addStretch()
        right.addLayout(buttons)
        right.addStretch()
        line.addLayout(right, 1)
        rows.addWidget(holder)
        self.area_card = section
        box.addWidget(section)

        section, rows = self.section("Capture outline", "Shows the capture area on screen. MASSAB doesn't capture "
                                                        "the outline.")
        self.overlay_edit = self.bind("overlay", self.segmented(OUTLINE_WHEN.items()))
        self.add_rows(rows, [
            self.setting_row("Show outline", self.overlay_edit),
            self.setting_row("Highlight detected text", self.bind("overlay_reads", Toggle()),
                             tip="Outlines each line of text as it's read, with the text it was read as"),
        ])
        box.addWidget(section)
        box.addStretch()
        return page

    def build_settings_page(self):
        page, box = self.page(scroll=True)
        self.settings_page = page
        box.addWidget(self.lock_note())

        section, rows = self.section("Codes")
        self.words_edit = self.bind("words", QSpinBox(minimum=0, maximum=10, suffix=" words", specialValueText="Full code"))
        self.gap_edit = self.bind("end_gap", QDoubleSpinBox(minimum=1, maximum=30, suffix=" s", decimals=1))
        self.paste_edit = self.bind("paste", Toggle())
        self.delay_edit = self.bind("key_delay_ms", QSpinBox(minimum=5, maximum=60, suffix=" ms"))
        for field in (self.words_edit, self.gap_edit, self.delay_edit):
            field.setFixedWidth(FIELD_WIDTH)
        self.add_rows(rows, [
            self.setting_row("Copy after", self.words_edit,
                             tip="Copies the code once this many words are in, then updates it as more arrive"),
            self.setting_row("Code timeout", self.gap_edit, tip="A code ends after this long without a new word"),
            self.setting_row("Paste automatically", self.paste_edit, "Pastes into the active window"),
            self.setting_row("Key delay", self.delay_edit, "Increase if pasted codes are missing letters"),
            self.setting_row("Play a sound on copy", self.bind("sound", Toggle())),
        ])
        self.codes_card = self.paste_card = section
        box.addWidget(section)

        section, rows = self.section("AI")
        self.model_edit = self.bind("model", self.segmented((m, MODEL_NAMES.get(m, m)) for m in MODELS))
        facts = QPushButton("Open", objectName="small")
        facts.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(FACTS_PATH)))
        self.add_rows(rows, [
            self.setting_row("Model", self.model_edit, "2B uses less video memory"),
            self.setting_row("Turn on when MASSAB opens", self.bind("ai_autoload", Toggle()),
                             tip="So the first riddle doesn't wait for the AI to start"),
            self.setting_row("Game facts", facts, "Changes apply the next time the AI starts",
                             tip="The file riddle and chat answers come from"),
        ])
        box.addWidget(section)
        box.addWidget(self.build_online_section())

        section, rows = self.section("In-game overlay", "Shows each result in a corner of the screen.")
        self.hud_edit = self.bind("hud", Toggle())
        self.add_rows(rows, [
            self.setting_row("Show overlay", self.hud_edit),
            self.setting_row("Position", self.bind("hud_corner", self.combo((corner, corner.capitalize())
                                                                            for corner in HUD_CORNERS))),
            self.setting_row("Size", self.bind("hud_size", self.segmented(HUD_SIZE_NAMES.items()))),
        ])
        box.addWidget(section)

        section, rows = self.section("General")
        self.add_rows(rows, [
            self.setting_row("Start on launch", self.bind("auto_start", Toggle()),
                             tip="Starts detecting as soon as MASSAB opens"),
            self.setting_row("Always on top", self.bind("on_top", Toggle())),
        ])
        box.addWidget(section)
        self.updates_section = self.build_updates_section()
        box.addWidget(self.updates_section)
        box.addStretch()
        return page

    def build_updates_section(self):
        section, rows = self.section("Updates")
        self.updates_edit = self.bind("updates", self.segmented(UPDATE_MODES.items()))
        self.update_status = label("", "hint", wrap=True)
        self.update_action = QPushButton("Check now", objectName="small")
        self.update_action.clicked.connect(self.update_action_clicked)
        how = ("Automatic installs updates when you close MASSAB" if INSTALLED else
               "Running from source, so updates are only announced")
        self.add_rows(rows, [self.setting_row("Check for updates", self.updates_edit, how, tip=UPDATES_TIP),
                             self.setting_row(f"Version {VERSION}", self.update_action, self.update_status)])
        return section

    def build_online_section(self):
        section, rows = self.section("Online search")
        self.online_edit = self.bind("online", Toggle())
        self.web_edit = self.bind("web_search", self.segmented(SEARCH_NAMES.items()))
        self.key_edit = QLineEdit(echoMode=QLineEdit.EchoMode.Password)
        self.key_edit.setFixedWidth(FIELD_WIDTH + 30)
        self.key_edit.editingFinished.connect(self.save_key)
        self.forget_button = QPushButton("Remove", objectName="small")
        self.forget_button.setToolTip("Delete the saved key from Windows Credential Manager")
        self.forget_button.clicked.connect(self.forget_key)
        key_box = QWidget()
        row = QHBoxLayout(key_box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(self.key_edit)
        row.addWidget(self.forget_button)
        self.live_rows = [
            self.setting_row("Search provider", self.web_edit, "Optional. Requires your own API key.",
                             tip="Tavily's free plan includes 1,000 searches a month."),
            self.setting_row("API key", key_box, tip="Stored in Windows Credential Manager. A TAVILY_API_KEY or "
                                                     "BRAVE_API_KEY environment variable is used instead if set."),
        ]
        self.add_rows(rows, [self.setting_row("Search online", self.online_edit,
                                              "For riddles about recent updates. Only the riddle text is sent.",
                                              tip=ONLINE_TIP)] + self.live_rows)
        self.show_live_settings()
        return section

    def show_live_settings(self):
        """Grey out what doesn't apply, and say where the key comes from without ever showing it."""
        online, provider = self.settings["online"], self.settings["web_search"]
        for row in self.live_rows:
            row.setEnabled(online)
        name = WEB_SEARCHES.get(provider, "")
        searching = online and provider != "off"
        environment = searching and keystore.from_environment(provider)
        saved = searching and not environment and bool(keystore.saved(provider))
        self.live_rows[1].setEnabled(searching and not environment)
        self.forget_button.setVisible(saved)
        if provider == "off":
            text = "Choose a provider first"
        elif environment:
            text = f"Using {keystore.ENVIRONMENT[provider]}"
        elif saved:
            text = "Saved"
        else:
            text = f"Paste your {name} key"
        self.key_edit.setPlaceholderText(text)

    def save_key(self):
        key, provider = self.key_edit.text().strip(), self.settings["web_search"]
        if not key or provider == "off":
            return
        self.key_edit.clear()
        try:
            keystore.save(provider, key)
        except (OSError, ValueError) as e:
            self.log(f"Couldn't save the {WEB_SEARCHES[provider]} key: {e}")
        else:
            self.log(f"Saved the {WEB_SEARCHES[provider]} key.")
        self.show_live_settings()

    def forget_key(self):
        provider = self.settings["web_search"]
        keystore.forget(provider)
        self.log(f"Removed the {WEB_SEARCHES.get(provider, '')} key.")
        self.show_live_settings()

    # Controls bound to a setting.

    def combo(self, items):
        widget = QComboBox()
        for value, text in items:
            widget.addItem(text, value)
        return widget

    def segmented(self, items):
        return Segmented((text, value) for value, text in items)

    def bind(self, key, widget):
        """Show a setting in a control, and save it whenever the control changes."""
        value = self.settings[key]
        if isinstance(widget, QCheckBox):
            widget.setChecked(value)
            widget.toggled.connect(lambda v: self.set(key, v))
        elif isinstance(widget, (QSpinBox, QDoubleSpinBox)):
            widget.setValue(value)
            widget.valueChanged.connect(lambda v: self.set(key, v))
            edit = widget.findChild(QLineEdit)
            if edit is not None:
                edit.setTextMargins(6, 0, 0, 0)     # line the number up with the text in other fields
        elif isinstance(widget, (QComboBox, Segmented)):
            widget.setCurrentIndex(max(0, widget.findData(value)))
            widget.currentIndexChanged.connect(lambda i: self.set(key, widget.itemData(i)))
        return widget

    # --- settings -------------------------------------------------------------

    def set(self, key, value):
        old, self.settings[key] = self.settings[key], value
        if key == "on_top":
            self.apply_on_top()
        elif key == "model" and value != old:
            self.engine.options.model = value
            self.engine.stop_ai()
            self.show_ai("off")
        elif key in ("online", "web_search"):
            self.engine.configure_live(**{key: value})
            self.show_live_settings()
        elif key == "updates":
            self.show_update()
            if value != "off" and self.update_state == "idle":
                self.check_updates(manual=False)
        if key.startswith("hud") or key in ("monitor", "region"):
            self.style_hud()
        if key.startswith("overlay") or key in ("monitor", "region"):
            self.update_overlay()
        self.save()

    def apply_on_top(self):
        on = self.settings["on_top"]
        if bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint) != on:
            shown = self.isVisible()
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, on)
            if shown:
                self.show()     # changing a window's flags hides it

    def chime(self):
        if self.settings["sound"] and sys.platform == "win32":
            import winsound
            winsound.MessageBeep(winsound.MB_OK)    # returns at once; Windows plays it

    def save(self):
        try:
            save_settings(self.settings, self.settings_path)
        except OSError as e:
            self.log(f"Couldn't save settings: {e}")

    def use_area(self, text):
        self.set("region", text)

    def use_whole_monitor(self):
        monitor = self.monitor_rect()
        if monitor is None:
            self.log("That monitor isn't connected.")
            return
        self.use_area(",".join(str(v) for v in monitor))

    def pick_area(self):
        monitor = self.monitor_rect()
        screen = screen_for(monitor) if monitor else QGuiApplication.primaryScreen()
        current = self.current_area()
        self.picker = AreaPicker(screen, current)
        self.picker.picked.connect(self.area_picked)
        self.picker.destroyed.connect(lambda: setattr(self, "picker", None))
        self.picker.open()

    def area_picked(self, area):
        self.use_area(",".join(str(v) for v in area))
        self.log(f"Capture area set to {area[2]} × {area[3]}.")
        self.activateWindow()

    def find_monitors(self):
        try:
            return monitor_rects()
        except Exception:   # no capture at all, e.g. a remote session
            return []

    def fill_monitors(self):
        """One item per monitor, with its size, plus the saved one if it isn't plugged in."""
        combo, chosen = self.monitor_edit, self.settings["monitor"]
        combo.blockSignals(True)
        combo.clear()
        for n, (_, _, w, h) in enumerate(self.monitors[1:], start=1):
            combo.addItem(f"{n} · {w} × {h}", n)
        if combo.findData(chosen) < 0:
            combo.addItem(f"{chosen} · not connected", chosen)
        combo.setCurrentIndex(combo.findData(chosen))
        combo.blockSignals(False)

    def screens_changed(self, *_):
        self.monitors = self.find_monitors()
        self.fill_monitors()
        self.style_hud()
        self.update_overlay()

    def monitor_rect(self):
        n = self.settings["monitor"]
        return self.monitors[n] if 0 < n < len(self.monitors) else None

    def current_area(self):
        """What will be captured, in physical pixels, or None if the settings don't say anything usable."""
        try:
            region = parse_region(self.settings["region"])
        except ValueError:
            return None
        return capture_area(self.settings["monitor"], region, self.monitors)

    def update_overlay(self):
        s = self.settings
        area, monitor = self.current_area(), self.monitor_rect()
        if area is None:
            caption = "No capture area" if monitor else "Monitor not connected"
        else:
            caption = f"{area[2]} × {area[3]}" + ("" if s["region"] else "  ·  top half")
        self.preview.set_state(monitor, area, OUTLINE_COLOR, caption)
        self.overlay.set_look(OUTLINE_COLOR, OUTLINE_WIDTH, OUTLINE_OPACITY, s["overlay_reads"])
        show = area is not None and (s["overlay"] == "always" or (s["overlay"] == "watching" and self.watching))
        if show:
            self.overlay.set_area(area)
        self.overlay.setVisible(show)
        self.engine.options.show_reads = self.wants_reads()
        if not (self.watching and self.wants_reads()):
            self.overlay.set_reads([])

    def style_hud(self):
        s = self.settings
        area = self.current_area() or self.monitor_rect()
        self.hud.set_look(s["hud_corner"], s["hud_size"], screen_for(area) if area else None)
        self.hud.setVisible(s["hud"])

    # --- watching -------------------------------------------------------------

    def toggle_watching(self):
        if self.worker and self.worker.is_alive():
            self.start_button.setEnabled(False)
            self.start_button.setText("Stopping")
            self.engine.stop()
            return
        try:
            region = parse_region(self.settings["region"])
        except ValueError:
            self.log("The capture area isn't valid. Select it again on the Capture tab.")
            return
        self.engine.options = self.options()
        self.engine.reset()
        self.engine.stopping.clear()
        self.worker = threading.Thread(target=self.watch, args=(region,), daemon=True)
        self.worker.start()
        self.show_watching(True)

    def watch(self, region):
        """Runs on the worker thread. Anything going wrong has to reach the
        window, or detection would just silently stop."""
        try:
            self.engine.run(frames_from_screen(RIDDLE_FPS, self.settings["monitor"], region, self.engine.screen_blocked))
        except Exception as e:
            self.relay.emit("error", {"message": f"Detection stopped: {e}"})
        self.relay.emit("stopped", {})

    def show_watching(self, watching):
        """Settings that are only read when MASSAB starts can't change while it runs."""
        self.watching = watching
        for widget in (self.codes_card, self.paste_card, self.area_card, self.model_edit):
            widget.setEnabled(not watching)
        for note in self.lock_notes:
            note.setVisible(watching)
        self.start_button.setText("Stop" if watching else "Start")
        self.start_button.setProperty("running", watching)
        self.start_button.style().polish(self.start_button)
        self.status_label.setText("Running" if watching else "Stopped")
        self.status_label.setProperty("live", watching)
        self.status_label.style().polish(self.status_label)
        self.status_light.set("", "green" if watching else "gray")
        self.update_overlay()

    # --- the AI ---------------------------------------------------------------

    def toggle_ai(self):
        model = self.settings["model"]
        if self.ai_state == "ready":
            self.engine.stop_ai()
        elif not ai_installed(model):
            self.show_ai("installing")
            threading.Thread(target=self.install_ai, args=(model,), daemon=True).start()
        else:
            self.load_ai()

    def load_ai(self):
        self.show_ai("loading")
        threading.Thread(target=self.engine.start_ai, daemon=True).start()

    def install_ai(self, model):
        def progress(name, done, total):
            self.relay.emit("download", {"name": name, "done": done, "total": total})
        try:
            setup_ai.install_runtime(progress)
            setup_ai.install_model(model, progress)
        except (OSError, SystemExit) as e:
            self.relay.emit("error", {"message": f"Couldn't install the AI: {e}"})
            self.relay.emit("ai", {"state": "off"})
            return
        self.relay.emit("installed", {})

    def show_ai(self, state):
        self.ai_state = state
        if state == "off" and not ai_installed(self.settings["model"]):
            text, button, light = "AI", "Install", "gray"
        else:
            text, button, light = {"off": ("AI off", "Turn on", "gray"), "ready": ("AI on", "Turn off", "green"),
                                   "loading": ("AI starting", "Turn on", "amber"),
                                   "installing": ("AI", "Installing", "amber")}[state]
        self.ai_label.setText(text)
        self.ai_light.set("", light)
        self.ai_button.setText(button)
        self.ai_button.setToolTip("Downloads the AI model, about 3 GB. Riddles need it; codes don't."
                                  if button == "Install" else "")
        self.ai_button.setEnabled(state in ("off", "ready"))
        if state != "ready":
            self.stop_chat("the AI turned off")
        self.show_chat_state()

    def show_download(self, e):
        """The download's progress, in the VRAM meter's place: there's no AI using VRAM yet."""
        if self.ai_state != "installing" or not e["total"]:
            return
        percent = e["done"] * 100 // e["total"]
        self.vram_label.setText(f"Downloading {percent}%")
        self.vram_label.setToolTip("You can close MASSAB. The download continues next time.")
        self.vram_bar.setMaximum(1000)
        self.vram_bar.setValue(e["done"] * 1000 // e["total"])
        self.vram_bar.setProperty("low", False)
        self.vram_bar.style().polish(self.vram_bar)
        self.vram_label.show()
        self.vram_bar.show()
        self.chat_banner_text.setText(f"Downloading the AI: {percent}%")

    def check_vram(self):
        if self.ai_state == "installing":
            return      # the meter is showing the download
        # Only the AI needs the VRAM; without it there's no reason to run nvidia-smi every few seconds.
        if not ai_installed(self.settings["model"]):
            self.vram_label.hide()
            self.vram_bar.hide()
            return
        self.vram_label.show()
        threading.Thread(target=lambda: self.relay.emit("vram", {"memory": gpu_memory()}), daemon=True).start()

    def show_vram(self, memory):
        self.vram_bar.setVisible(memory is not None)
        if memory is None:
            self.vram_label.setText("VRAM unavailable")
            return
        used, total = memory
        low = total - used < LOW_VRAM_MIB
        self.vram_label.setText(f"VRAM {'low: ' if low else ''}{used / 1024:.1f}/{total / 1024:.1f} GB")
        self.vram_label.setToolTip("The game and the AI share video memory. Close other apps if riddles slow down."
                                   if low else "Video memory in use")
        self.vram_bar.setMaximum(total)
        self.vram_bar.setValue(used)
        self.vram_bar.setProperty("low", low)
        self.vram_bar.style().polish(self.vram_bar)

    # --- chat -----------------------------------------------------------------

    def show_chat_state(self):
        ready = self.ai_state == "ready"
        self.send_button.setEnabled(ready or self.chat_bubble is not None)
        self.chat_banner.setVisible(not ready)
        if self.ai_state in ("loading", "installing"):
            self.chat_banner_text.setText("The AI is starting.")
            self.chat_load_button.hide()
        else:
            installed = ai_installed(self.settings["model"])
            self.chat_banner_text.setText("Turn on the AI to chat." if installed else
                                          "Chat needs the AI model, about 3 GB.")
            self.chat_load_button.setText("Turn on" if installed else "Install")
            self.chat_load_button.show()

    def bubble_width(self):
        return max(240, int(self.chat_scroll.viewport().width() * 0.78))

    def set_bubble_text(self, bubble, text):
        """Word-wrapped labels guess a narrow width, so size the bubble from the text itself."""
        bubble.text.setText(text)
        doc = QTextDocument()
        doc.setDefaultFont(bubble.text.font())
        doc.setDocumentMargin(0)
        if bubble.text.textFormat() == Qt.TextFormat.MarkdownText:
            doc.setMarkdown(text)
        else:
            doc.setPlainText(text)
        limit = self.bubble_width() - 32
        doc.setTextWidth(limit)
        bubble.text.setMinimumWidth(min(limit, int(doc.idealWidth()) + 4))
        bubble.setMaximumWidth(self.bubble_width())

    def add_bubble(self, role, text):
        self.chat_empty.hide()
        bubble = QFrame(objectName="bubbleUser" if role == "user" else "bubbleAi")
        inner = QVBoxLayout(bubble)
        inner.setContentsMargins(14, 9, 14, 9)
        bubble.text = QLabel(wordWrap=True)
        bubble.text.setTextFormat(Qt.TextFormat.PlainText if role == "user" else Qt.TextFormat.MarkdownText)
        bubble.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        inner.addWidget(bubble.text)
        self.set_bubble_text(bubble, text)
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        if role == "user":
            row.addStretch()
        row.addWidget(bubble)
        if role != "user":
            row.addStretch()
        self.chat_list.insertWidget(self.chat_list.count() - 1, holder)
        self.bubbles.append((holder, bubble))
        self.chat_pinned = True
        return bubble

    def send_chat(self, text=None):
        """Send the typed message, or text. While a reply comes in, the button stops it instead."""
        if self.chat_bubble is not None:
            self.stop_chat("")
            return
        text = (self.chat_input.toPlainText() if text is None else text).strip()
        if not text or self.ai_state != "ready":
            return
        self.chat_input.clear()
        self.chat_history.append({"role": "user", "content": text})
        self.add_bubble("user", text)
        self.chat_bubble = self.add_bubble("ai", "...")
        self.chat_partial, self.chat_stop_reason = "", ""
        self.chat_job += 1
        self.chat_cancel = threading.Event()
        self.send_button.setText("Stop")
        self.show_chat_state()
        solver = self.engine.solver
        facts = solver.facts if solver else None
        live = self.engine.live if self.settings["online"] else None
        threading.Thread(target=self.chat_worker,
                         args=(self.chat_job, list(self.chat_history), facts, self.chat_cancel, live),
                         daemon=True).start()

    def chat_worker(self, job, history, facts, cancel, live=None):
        """Runs on its own thread. A question about now is searched for first, if
        online search is on."""
        question, now = history[-1]["content"], today.local_now()
        try:
            lines = chat.pick_facts(facts, question) if facts else []
            found_text = ""
            needs = lookup.classify(question)
            if live is not None and live.enabled and needs.live:
                self.relay.emit("chat_note", {"job": job, "text": "*Searching online...*"})
                found = live.gather(question, needs, now, cancel.is_set)
                if found is None:
                    self.relay.emit("chat_done", {"job": job, "reply": None, "error": None})
                    return
                found_text = lookup.live_section(found, needs, now, strict=False)
            reply = chat.stream_reply(chat.build_messages(history, lines, today.describe(now), found_text),
                                      lambda text: self.relay.emit("chat_text", {"job": job, "text": text}), cancel)
        except chat.ERRORS as e:
            self.relay.emit("chat_done", {"job": job, "reply": None, "error": str(e)})
            return
        self.relay.emit("chat_done", {"job": job, "reply": reply, "error": None})

    def stop_chat(self, reason):
        """Safe from any thread. reason finishes "Stopped: ..."; "" when you stopped it yourself."""
        if self.chat_bubble is not None and not self.chat_cancel.is_set():
            self.chat_stop_reason = reason
            self.chat_cancel.set()

    def on_chat_text(self, e):
        if e["job"] == self.chat_job and self.chat_bubble is not None:
            self.chat_partial = e["text"]
            self.set_bubble_text(self.chat_bubble, e["text"])

    def on_chat_done(self, e):
        if e["job"] != self.chat_job or self.chat_bubble is None:
            return
        bubble, self.chat_bubble = self.chat_bubble, None
        partial = self.chat_partial.strip()
        if e["error"]:
            bubble.setObjectName("bubbleError")
            bubble.style().polish(bubble)
            self.set_bubble_text(bubble, f"Couldn't get a reply: {e['error']}")
            self.chat_history.pop()
        elif e["reply"] is None:
            note = f"*Stopped: {self.chat_stop_reason}.*" if self.chat_stop_reason else "*Stopped.*"
            self.set_bubble_text(bubble, f"{partial}\n\n{note}" if partial else note)
            if partial:
                self.chat_history.append({"role": "assistant", "content": partial})
            else:
                self.chat_history.pop()
        else:
            reply = e["reply"].strip() or "No reply."
            self.set_bubble_text(bubble, reply)
            self.chat_history.append({"role": "assistant", "content": reply})
        self.send_button.setText("Send")
        self.show_chat_state()

    def new_chat(self):
        self.stop_chat("new chat")
        self.chat_bubble = None
        self.chat_job += 1
        self.chat_history.clear()
        for holder, _ in self.bubbles:
            holder.hide()
            holder.deleteLater()
        self.bubbles.clear()
        self.chat_empty.show()
        self.send_button.setText("Send")
        self.show_chat_state()

    # --- updates --------------------------------------------------------------

    def check_updates(self, manual=False):
        """Ask GitHub, on a thread. The timed checks follow the setting; Check now always asks."""
        if self.update_state in ("checking", "downloading", "ready"):
            return
        if not manual and self.settings["updates"] == "off":
            return
        self.update_state = "checking"
        self.show_update()
        threading.Thread(target=self.update_worker, args=(manual,), daemon=True).start()

    def update_worker(self, manual):
        """Runs on its own thread."""
        try:
            release = updater.latest()
        except updater.UpdateError as e:
            self.relay.emit("update", {"state": "failed", "note": str(e), "manual": manual})
            return
        self.relay.emit("update", {"state": "available" if updater.newer(release) else "latest", "release": release,
                                   "manual": manual})

    def download_update(self):
        if self.release is None or self.update_state in ("downloading", "ready"):
            return
        release, shown = self.release, [-1]
        self.update_state, self.update_progress = "downloading", 0
        self.show_update()

        def progress(done, total):
            percent = done * 100 // total if total else 0
            if percent != shown[0]:
                shown[0] = percent
                self.relay.emit("update_progress", {"percent": percent})

        def work():
            try:
                path = updater.download(release, progress)
            except updater.UpdateError as e:
                self.relay.emit("update", {"state": "failed", "note": str(e), "manual": True, "release": release})
                return
            self.relay.emit("update", {"state": "ready", "path": path, "release": release})
        threading.Thread(target=work, daemon=True).start()

    def on_update(self, e):
        state, release = e["state"], e.get("release")
        self.update_state, self.update_note = state, e.get("note", "")
        if state in ("latest", "available", "failed"):
            self.update_checked = time.strftime("%H:%M")
        if state == "available" and release != self.release:
            self.log(f"Update available: MASSAB {release.label}")
        if state in ("available", "ready"):
            self.release = release
        if state == "failed" and e.get("manual"):
            self.log(f"Update failed: {self.update_note}")
        if state == "ready":
            self.update_path = e["path"]
            self.log(f"MASSAB {release.label} downloaded."
                     + (" It installs when you close MASSAB." if self.settings["updates"] == "auto" else ""))
        self.show_update()
        if state == "available" and self.settings["updates"] == "auto" and updater.can_install(release):
            self.download_update()

    def show_update(self):
        """The Updates row in Settings and the version in the status bar, for where an update has got to."""
        state, release = self.update_state, self.release
        name = release.label if release else ""
        installable = updater.can_install(release)
        bar, tone, status, action, enabled = f"v{VERSION}", "", "", "Check now", True
        if state == "idle":
            status = "Automatic checks are off." if self.settings["updates"] == "off" else "Not checked yet."
        elif state == "checking":
            status, enabled = "Checking...", False
        elif state == "latest":
            status = f"Up to date. Checked at {self.update_checked}."
        elif state == "failed":
            status, action = self.update_note, "Try again"
        elif state == "available":
            status = f"Version {name} is available."
            action = f"Install {name}" if installable else "View release"
            bar, tone = "Update available", "news"
        elif state == "downloading":
            status, enabled = f"Downloading version {name}: {self.update_progress}%", False
            bar = f"Downloading update {self.update_progress}%"
        elif state == "ready":
            status = f"Version {name} is ready to install." + (
                " It installs when you close MASSAB." if self.settings["updates"] == "auto" else "")
            action, bar, tone = "Restart now", "Restart to update", "news"
        self.update_status.setText(status)
        self.update_action.setText(action)
        self.update_action.setEnabled(enabled)
        self.update_button.setText(bar)
        self.update_button.setToolTip(status or "Updates")
        self.update_button.setProperty("tone", tone)
        self.update_button.style().polish(self.update_button)

    def update_clicked(self):
        """The status bar's version: news goes straight to the action, anything else opens Updates in Settings."""
        if self.update_state in ("available", "ready"):
            self.update_action_clicked()
            return
        self.show_page(PAGES.index("Settings"))
        self.settings_page.scroll.ensureWidgetVisible(self.updates_section)

    def update_action_clicked(self):
        """Check, install, restart, or open the release page, whichever applies."""
        if self.update_state == "ready":
            self.install_update(relaunch=True)
        elif self.update_state == "available":
            if updater.can_install(self.release):
                self.download_update()
            else:
                QDesktopServices.openUrl(QUrl(self.release.page))
        else:
            self.check_updates(manual=True)

    def install_update(self, relaunch):
        """Start the setup and close. With relaunch, MASSAB opens again once it's installed."""
        if not self.update_path or self.update_started:
            return
        try:
            updater.run_setup(self.update_path, relaunch)
        except OSError as e:
            self.log(f"Couldn't start the update: {e}")
            return
        self.update_started = True
        if relaunch:
            self.close()

    # --- events ---------------------------------------------------------------

    def log(self, text):
        self.log_view.appendHtml(f'<span style="color:{TEXT3}">{time.strftime("%H:%M:%S")}</span>&nbsp;&nbsp;'
                                 f'<span style="white-space:pre-wrap">{html.escape(text)}</span>')

    def show_answer(self, text, kind, detail="", times=None, total=None, guess="", pasted=None, sources=()):
        """times is (detect, ai, paste) in seconds, for the bar under a riddle's answer.
        pasted None leaves the paste chip as it was, for an answer that didn't change.
        guess is why the AI had to guess, if it did. sources is what was found
        online for it, listed on the Online chip."""
        self.live_label.setVisible(bool(sources))
        self.live_label.setToolTip("\n".join(f"{item.source}: {item.title}" + (f"\n    {item.url}" if item.url else "")
                                             for item in sources))
        self.answer_label.setText(text)
        self.answer_label.setProperty("empty", False)
        self.answer_label.style().polish(self.answer_label)
        self.fit_answer()
        self.kind_label.setText(kind.capitalize())     # "CODE" -> "Code"; the in-game overlay keeps capitals
        self.kind_label.setVisible(bool(kind))
        if pasted is not None:
            self.paste_label.setText("Pasted" if pasted else "Copied")
            self.paste_label.setProperty("tone", "good" if pasted else "plain")
            self.paste_label.style().polish(self.paste_label)
            self.paste_label.show()
        self.detail_label.setText(detail)
        self.detail_label.setVisible(bool(detail))
        self.total_label.setText(f"{total:.2f} s" if total is not None else "")
        self.total_label.setVisible(total is not None)
        self.guess_label.setText("Guess" if guess else "")
        self.guess_label.setToolTip(f"Not verified: {guess}." if guess else "")
        self.guess_label.setVisible(bool(guess))
        self.meta_row.show()
        if times:
            self.pipeline.show()
            self.pipeline.set_times(*times)
        else:
            self.pipeline.clear()
            self.pipeline.hide()
        self.copy_button.setEnabled(True)

    def fit_answer(self):
        """Shrink a long result until it fits, rather than cutting it off."""
        text, width = self.answer_label.text(), max(120, self.answer_label.width())
        font = self.answer_label.font()
        biggest, smallest = ANSWER_PT
        for size in range(biggest, smallest - 1, -1):
            font.setPointSize(size)
            if QFontMetrics(font).horizontalAdvance(text) <= width:
                break
        self.answer_label.setStyleSheet(f"font-size: {size}pt;")

    def copy_answer(self):
        QApplication.clipboard().setText(self.answer_label.text())
        self.log(f"Copied {self.answer_label.text()}")

    def on_event(self, kind, e):
        if kind == "building":
            self.log(f"Partial code: {e['code']}")
            self.hud.show_result(e["code"], "CODE", state="partial")
        elif kind == "code":
            # The chip says whether it pasted; the line below only explains a paste that didn't happen.
            note = note_text(e["note"])
            self.show_answer(e["code"], "CODE", note if ":" in note else "", pasted=was_pasted(e["note"]))
            self.log(f"Code: {e['code']}{e['note']}")
            self.hud.show_result(e["code"], "CODE", state="pasted" if was_pasted(e["note"]) else "copied")
            if e["note"]:
                self.chime()
        elif kind == "done":
            self.log(f"Code complete: {e['code']}")
        elif kind == "riddle":
            self.log(f"Riddle: {e['text']}")
            self.detail_label.setText(e["text"])
            self.detail_label.show()
            self.hud.show_result("Solving", "RIDDLE")
        elif kind == "answer":
            self.on_answer(e)
            if e["note"]:
                self.chime()
        elif kind == "no_answer":
            flag = getattr(e["solved"], "flag", "")
            self.log(f"No answer. The AI replied {e['solved'].reply!r}" + (f" ({flag})" if flag else ""))
            self.hud.show_result("No answer", "RIDDLE")
        elif kind == "lookup":
            self.log(e["note"])
            if e["state"] == "searching":
                self.hud.show_result("Searching", "RIDDLE")
        elif kind == "rows":
            if self.watching:
                self.overlay.set_reads(e["boxes"])
        elif kind == "ai":
            self.show_ai(e["state"])
            self.log({"ready": "AI on", "off": "AI off"}.get(e["state"], f"AI {e['state']}"))
        elif kind == "installed":
            self.log("AI installed.")
            self.load_ai()
        elif kind == "download":
            self.show_download(e)
        elif kind == "vram":
            self.show_vram(e["memory"])
        elif kind == "chat_text":
            self.on_chat_text(e)
        elif kind == "chat_note":
            if e["job"] == self.chat_job and self.chat_bubble is not None and not self.chat_partial:
                self.set_bubble_text(self.chat_bubble, e["text"])
        elif kind == "chat_done":
            self.on_chat_done(e)
        elif kind == "update":
            self.on_update(e)
        elif kind == "update_progress":
            self.update_progress = e["percent"]
            self.show_update()
        elif kind == "error":
            self.log(f"Error: {e['message']}")
        elif kind == "stopped":
            self.start_button.setEnabled(True)
            self.show_watching(False)

    def on_answer(self, e):
        solved, total, paste = e["solved"], e["total"], e["paste"]
        detect = max(0.0, total - solved.seconds - paste)
        flag = getattr(solved, "flag", "") or "no fact matched"
        sources = getattr(solved, "sources", [])
        self.show_answer(solved.answer, "RIDDLE", solved.riddle, (detect, solved.seconds, paste), total,
                         flag if solved.guess else "", None if e["unchanged"] else was_pasted(e["note"]), sources)
        clock = getattr(solved, "basis", "") == "clock"
        how = "  (guess)" if solved.guess else "  (from today's date)" if clock else ""
        self.log(f"Answer: {solved.answer}{e['note']}  [{total:.2f} s]{how}")
        if sources:
            self.log("Sources: " + "; ".join(f"{item.source}, {item.title}" + (f" ({item.url})" if item.url else "")
                                             for item in sources))
        state = "same" if e["unchanged"] else "pasted" if was_pasted(e["note"]) else "copied"
        self.hud.show_result(solved.answer, "RIDDLE", f"{total:.2f} s", state, solved.guess)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_answer()
        for _, bubble in self.bubbles:
            self.set_bubble_text(bubble, bubble.text.text())

    def closeEvent(self, event):
        self.vram_timer.stop()
        self.stop_chat("MASSAB closed")
        self.engine.stop()
        if self.worker:
            self.worker.join(2)
        self.engine.stop_ai()
        self.hud.close()
        self.overlay.close()
        self.save()
        # A downloaded update installs on the way out, out of sight, when updates are automatic.
        if self.update_state == "ready" and self.settings["updates"] == "auto":
            self.install_update(relaunch=False)
        super().closeEvent(event)


def main():
    use_own_taskbar_icon()
    app = QApplication(sys.argv)
    apply(app)
    app.setWindowIcon(window_icon())
    panel = Panel(load_settings())
    # Held until MASSAB closes, so an update's setup waits for that.
    panel.instance_mutex = updater.hold_instance_mutex()
    panel.apply_on_top()
    panel.show()
    if panel.settings["auto_start"]:
        QTimer.singleShot(0, panel.toggle_watching)
    threading.Thread(target=ensure_shortcut, daemon=True).start()
    if INSTALLED:
        threading.Thread(target=updater.clean, daemon=True).start()
    QTimer.singleShot(UPDATE_FIRST_MS, lambda: panel.check_updates(manual=False))
    panel.update_timer.start()
    # A riddle can't wait for the model to load, so start on that right away.
    if panel.settings["ai_autoload"] and ai_installed(panel.settings["model"]):
        panel.load_ai()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
