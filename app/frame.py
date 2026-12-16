"""MASSAB's own title bar, the way Spotify and Windows Terminal do it: the
name, the tabs, Start and the window buttons share one bar at the top.

To Windows it stays an ordinary window, so it keeps its shadow, Snap,
resizing from every edge, the minimize and maximize animations, and the
system menu on Alt+Space. Two messages do it: WM_NCCALCSIZE hands the whole
window to MASSAB, so Windows draws no title bar of its own, and WM_NCHITTEST
tells Windows which parts are edges to resize from and which parts of the bar
to drag by. Dragging, double-clicking and right-clicking the bar are then
Windows' own.

Off Windows (and in the tests, which run without a screen) the window keeps
its normal title bar and none of this runs.
"""
import ctypes
import ctypes.wintypes as w
import sys

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QGuiApplication

WM_NCCALCSIZE, WM_NCHITTEST = 0x0083, 0x0084
HTCAPTION = 2
HTLEFT, HTRIGHT, HTTOP, HTTOPLEFT, HTTOPRIGHT, HTBOTTOM, HTBOTTOMLEFT, HTBOTTOMRIGHT = range(10, 18)
GWL_STYLE = -16
WS_CAPTION, WS_THICKFRAME, WS_SYSMENU = 0x00C00000, 0x00040000, 0x00080000
WS_MINIMIZEBOX, WS_MAXIMIZEBOX = 0x00020000, 0x00010000
SWP_FRAMECHANGED = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020     # no size, move, z-order or activation
SM_CXSIZEFRAME, SM_CYSIZEFRAME, SM_CXPADDEDBORDER = 32, 33, 92
ABM_GETSTATE, ABM_GETTASKBARPOS, ABS_AUTOHIDE = 0x4, 0x5, 0x1
EDGE = 6        # px in from an edge that resize the window


class MARGINS(ctypes.Structure):
    _fields_ = [("left", ctypes.c_int), ("right", ctypes.c_int), ("top", ctypes.c_int), ("bottom", ctypes.c_int)]


class NCCALCSIZE_PARAMS(ctypes.Structure):
    _fields_ = [("rgrc", w.RECT * 3), ("lppos", ctypes.c_void_p)]


class APPBARDATA(ctypes.Structure):
    _fields_ = [("cbSize", w.DWORD), ("hWnd", w.HWND), ("uCallbackMessage", w.UINT), ("uEdge", w.UINT),
                ("rc", w.RECT), ("lParam", w.LPARAM)]


def supported():
    return sys.platform == "win32" and QGuiApplication.platformName() == "windows"


def prepare(window):
    """Before the window is shown: no title bar from Windows."""
    if supported():
        window.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)


def restyle(window):
    """Give the frameless window back what a normal one has: a resizable frame,
    the minimize and maximize buttons Windows animates with, and a shadow. Call
    it whenever the window is shown, since Qt makes a new one when its flags change."""
    if not supported():
        return
    user32 = ctypes.windll.user32
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.GetWindowLongPtrW.argtypes = [w.HWND, ctypes.c_int]
    user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.argtypes = [w.HWND, ctypes.c_int, ctypes.c_ssize_t]
    hwnd = w.HWND(int(window.winId()))
    style = user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
    wanted = style | WS_CAPTION | WS_THICKFRAME | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX
    if wanted != style:
        user32.SetWindowLongPtrW(hwnd, GWL_STYLE, wanted)
    try:
        ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(MARGINS(0, 0, 1, 0)))
    except (AttributeError, OSError):
        pass
    user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, SWP_FRAMECHANGED)


def frame_size(hwnd):
    """How far a maximized window hangs past the screen's edges: its resize frame."""
    user32 = ctypes.windll.user32
    try:
        dpi = user32.GetDpiForWindow(hwnd)
        metric = lambda index: user32.GetSystemMetricsForDpi(index, dpi)    # noqa: E731
    except AttributeError:      # Windows 10 before 1607
        metric = user32.GetSystemMetrics
    padding = metric(SM_CXPADDEDBORDER)
    return metric(SM_CXSIZEFRAME) + padding, metric(SM_CYSIZEFRAME) + padding


def autohide_taskbar_edge():
    """The screen edge an auto-hiding taskbar sits on (0 left, 1 top, 2 right, 3 bottom), or None."""
    shell = ctypes.windll.shell32
    data = APPBARDATA(cbSize=ctypes.sizeof(APPBARDATA))
    if not shell.SHAppBarMessage(ABM_GETSTATE, ctypes.byref(data)) & ABS_AUTOHIDE:
        return None
    shell.SHAppBarMessage(ABM_GETTASKBARPOS, ctypes.byref(data))
    return data.uEdge


def handle(window, message, is_title_bar):
    """window.nativeEvent's work, as (handled, result). is_title_bar(point) says
    whether a point in the window is bar to drag by rather than something to click."""
    msg = w.MSG.from_address(int(message))
    if msg.message == WM_NCCALCSIZE:
        if not msg.wParam:
            return False, 0
        # Windows' own state: Qt only learns the window was maximized or restored after this message.
        if ctypes.windll.user32.IsZoomed(msg.hWnd):
            rect = ctypes.cast(msg.lParam, ctypes.POINTER(NCCALCSIZE_PARAMS)).contents.rgrc[0]
            dx, dy = frame_size(msg.hWnd)
            rect.left, rect.top, rect.right, rect.bottom = (rect.left + dx, rect.top + dy, rect.right - dx,
                                                            rect.bottom - dy)
            # Leave the auto-hiding taskbar a pixel to be woken by.
            edge = autohide_taskbar_edge()
            if edge == 0:
                rect.left += 2
            elif edge == 1:
                rect.top += 2
            elif edge == 2:
                rect.right -= 2
            elif edge == 3:
                rect.bottom -= 2
        return True, 0
    if msg.message == WM_NCHITTEST:
        # The point Windows asks about, in screen pixels, made a point in the window in Qt's units.
        where = w.POINT(ctypes.c_short(msg.lParam & 0xFFFF).value, ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value)
        ctypes.windll.user32.ScreenToClient(msg.hWnd, ctypes.byref(where))
        ratio = window.devicePixelRatioF() or 1.0
        point = QPoint(int(where.x / ratio), int(where.y / ratio))
        x, y, width, height = point.x(), point.y(), window.width(), window.height()
        if not ctypes.windll.user32.IsZoomed(msg.hWnd) and not window.isFullScreen():
            left, right, top, bottom = x < EDGE, x >= width - EDGE, y < EDGE, y >= height - EDGE
            for hit, code in (((top and left), HTTOPLEFT), ((top and right), HTTOPRIGHT),
                              ((bottom and left), HTBOTTOMLEFT), ((bottom and right), HTBOTTOMRIGHT),
                              (left, HTLEFT), (right, HTRIGHT), (top, HTTOP), (bottom, HTBOTTOM)):
                if hit:
                    return True, code
        if is_title_bar(point):
            return True, HTCAPTION
    return False, 0
