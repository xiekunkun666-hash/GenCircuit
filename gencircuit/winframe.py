import ctypes as ct
from ctypes import wintypes as wt
import traceback

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QWindow
from PySide6.QtQuick import QQuickItem


USER = ct.WinDLL('user32', use_last_error=True)
COMCTL = ct.WinDLL('comctl32', use_last_error=True)
DWM = ct.WinDLL('dwmapi', use_last_error=True)
SHELL = ct.WinDLL('shell32', use_last_error=True)
SUBCLASS = ct.WINFUNCTYPE(wt.LPARAM, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM, ct.c_size_t, ct.c_size_t)
WM_NCDESTROY, WM_NCCALCSIZE, WM_NCHITTEST = 0x82, 0x83, 0x84
WM_NCMOUSEMOVE, WM_NCLBUTTONDOWN, WM_NCLBUTTONUP, WM_NCLBUTTONDBLCLK = 0xA0, 0xA1, 0xA2, 0xA3
WM_NCMOUSELEAVE, WM_MOUSEMOVE, WM_LBUTTONUP = 0x2A2, 0x200, 0x202
WM_CANCELMODE, WM_CAPTURECHANGED, WM_SYSCOMMAND = 0x1F, 0x215, 0x112
HTCLIENT, HTCAPTION, HTMAXBUTTON = 1, 2, 9
HTLEFT, HTRIGHT, HTTOP, HTTOPLEFT, HTTOPRIGHT = 10, 11, 12, 13, 14
HTBOTTOM, HTBOTTOMLEFT, HTBOTTOMRIGHT = 15, 16, 17
SC_MINIMIZE, SC_MAXIMIZE, SC_CLOSE, SC_RESTORE = 0xF020, 0xF030, 0xF060, 0xF120
FRAME_CHANGED = 0x0002 | 0x0004 | 0x0010 | 0x0020
NORMAL_STYLE = 0x00CF0000
POPUP_STYLE = 0x80000000


class MonitorInfo(ct.Structure):
    _fields_ = [('size', wt.DWORD), ('area', wt.RECT), ('work', wt.RECT), ('flags', wt.DWORD)]


class AppBarData(ct.Structure):
    _fields_ = [('size', wt.DWORD), ('window', wt.HWND), ('callback', wt.UINT), ('edge', wt.UINT),
                ('area', wt.RECT), ('param', wt.LPARAM)]


class TrackMouseEventInfo(ct.Structure):
    _fields_ = [('size', wt.DWORD), ('flags', wt.DWORD), ('window', wt.HWND), ('hover_time', wt.DWORD)]


class Margins(ct.Structure):
    _fields_ = [('left', ct.c_int), ('right', ct.c_int), ('top', ct.c_int), ('bottom', ct.c_int)]


def bind(dll, name, result, *arguments):
    function = getattr(dll, name)
    function.restype, function.argtypes = result, list(arguments)
    return function


set_subclass = bind(COMCTL, 'SetWindowSubclass', wt.BOOL, wt.HWND, SUBCLASS, ct.c_size_t, ct.c_size_t)
remove_subclass = bind(COMCTL, 'RemoveWindowSubclass', wt.BOOL, wt.HWND, SUBCLASS, ct.c_size_t)
next_subclass = bind(COMCTL, 'DefSubclassProc', wt.LPARAM, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
set_position = bind(USER, 'SetWindowPos', wt.BOOL, wt.HWND, wt.HWND, ct.c_int, ct.c_int, ct.c_int, ct.c_int, wt.UINT)
get_client = bind(USER, 'GetClientRect', wt.BOOL, wt.HWND, ct.POINTER(wt.RECT))
get_rect = bind(USER, 'GetWindowRect', wt.BOOL, wt.HWND, ct.POINTER(wt.RECT))
get_style = bind(USER, 'GetWindowLongW', wt.LONG, wt.HWND, ct.c_int)
set_style = bind(USER, 'SetWindowLongW', wt.LONG, wt.HWND, ct.c_int, wt.LONG)
zoomed = bind(USER, 'IsZoomed', wt.BOOL, wt.HWND)
dpi_for_window = bind(USER, 'GetDpiForWindow', wt.UINT, wt.HWND)
metrics_for_dpi = bind(USER, 'GetSystemMetricsForDpi', ct.c_int, ct.c_int, wt.UINT)
client_point = bind(USER, 'ScreenToClient', wt.BOOL, wt.HWND, ct.POINTER(wt.POINT))
cursor_position = bind(USER, 'GetCursorPos', wt.BOOL, ct.POINTER(wt.POINT))
monitor_for_rect = bind(USER, 'MonitorFromRect', wt.HMONITOR, ct.POINTER(wt.RECT), wt.DWORD)
monitor_info = bind(USER, 'GetMonitorInfoW', wt.BOOL, wt.HMONITOR, ct.POINTER(MonitorInfo))
app_bar_message = bind(SHELL, 'SHAppBarMessage', ct.c_size_t, wt.DWORD, ct.POINTER(AppBarData))
extend_frame = bind(DWM, 'DwmExtendFrameIntoClientArea', ct.c_long, wt.HWND, ct.POINTER(Margins))
track_mouse = bind(USER, 'TrackMouseEvent', wt.BOOL, ct.POINTER(TrackMouseEventInfo))
set_capture = bind(USER, 'SetCapture', wt.HWND, wt.HWND)
get_capture = bind(USER, 'GetCapture', wt.HWND)
release_capture = bind(USER, 'ReleaseCapture', wt.BOOL)
post_message = bind(USER, 'PostMessageW', wt.BOOL, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


def coordinates(value):
    return ct.c_short(value & 0xFFFF).value, ct.c_short((value >> 16) & 0xFFFF).value


def resize_hit(rect, x, y, horizontal, vertical):
    left, right = x < rect.left + horizontal, x >= rect.right - horizontal
    top, bottom = y < rect.top + vertical, y >= rect.bottom - vertical
    if top:
        return HTTOPLEFT if left else HTTOPRIGHT if right else HTTOP
    if bottom:
        return HTBOTTOMLEFT if left else HTBOTTOMRIGHT if right else HTBOTTOM
    return HTLEFT if left else HTRIGHT if right else HTCLIENT


def fit_maximized(rect):
    monitor = monitor_for_rect(ct.byref(rect), 2)
    info = MonitorInfo(size=ct.sizeof(MonitorInfo))
    if not monitor_info(monitor, ct.byref(info)):
        return
    area, work = info.area, info.work
    rect.left, rect.top = max(rect.left, work.left), max(rect.top, work.top)
    rect.right, rect.bottom = min(rect.right, work.right), min(rect.bottom, work.bottom)
    automatic = AppBarData(size=ct.sizeof(AppBarData), area=area)
    for edge, side, step in ((0, 'left', 1), (1, 'top', 1), (2, 'right', -1), (3, 'bottom', -1)):
        if getattr(rect, side) != getattr(area, side):
            continue
        automatic.edge = edge
        if app_bar_message(0xB, ct.byref(automatic)):
            setattr(rect, side, getattr(rect, side) + step)


class NativeFrame:
    instances = {}

    def __init__(self, window):
        self.window = window
        self.handle = int(window.winId())
        self.brand = window.findChild(QQuickItem, 'captionDragBrand')
        self.gap = window.findChild(QQuickItem, 'captionDragGap')
        self.max_button = window.findChild(QQuickItem, 'captionMaximize')
        self.callback = SUBCLASS(self.dispatch)
        self.hot = self.pressed = self.captured = False

    @classmethod
    def install(cls, window):
        flags = window.flags()
        window.setFlag(Qt.WindowType.FramelessWindowHint, True)
        frame = cls(window)
        size = wt.RECT()
        if not all((frame.brand, frame.gap, frame.max_button)) or not get_client(frame.handle, ct.byref(size)):
            window.setFlags(flags)
            return False
        if not set_subclass(frame.handle, frame.callback, 1, 0):
            window.setFlags(flags)
            return False
        cls.instances[frame.handle] = frame
        window.setProperty('customCaption', True)
        original_style = get_style(frame.handle, -16)
        set_style(frame.handle, -16, (original_style & ~POPUP_STYLE) | NORMAL_STYLE)
        extend_frame(frame.handle, ct.byref(Margins(0, 0, 0, 1)))
        if get_style(frame.handle, -16) & NORMAL_STYLE != NORMAL_STYLE or not set_position(frame.handle, None, 0, 0, size.right, size.bottom, FRAME_CHANGED):
            remove_subclass(frame.handle, frame.callback, 1)
            cls.instances.pop(frame.handle, None)
            window.setProperty('customCaption', False)
            set_style(frame.handle, -16, original_style)
            extend_frame(frame.handle, ct.byref(Margins()))
            window.setFlags(flags)
            return False
        window.captionMinimizeRequested.connect(frame.minimize)
        window.captionMaximizeRequested.connect(frame.toggle_maximize)
        window.captionCloseRequested.connect(frame.close)
        return True

    def hit(self, x, y):
        if self.window.visibility() == QWindow.Visibility.FullScreen:
            return HTCLIENT
        if not zoomed(self.handle):
            rect = wt.RECT()
            if get_rect(self.handle, ct.byref(rect)):
                dpi = dpi_for_window(self.handle) or 96
                padded = metrics_for_dpi(92, dpi)
                border = resize_hit(rect, x, y, metrics_for_dpi(32, dpi) + padded, metrics_for_dpi(33, dpi) + padded)
                if border != HTCLIENT:
                    return border
        point = wt.POINT(x, y)
        if client_point(self.handle, ct.byref(point)):
            pixel_ratio = self.window.devicePixelRatio()
            scene = QPointF(point.x / pixel_ratio, point.y / pixel_ratio)
            for item, kind in ((self.max_button, HTMAXBUTTON), (self.brand, HTCAPTION), (self.gap, HTCAPTION)):
                if item.isVisible() and item.contains(item.mapFromScene(scene)):
                    return kind
        return HTCLIENT

    def cursor_over_max(self):
        point = wt.POINT()
        return cursor_position(ct.byref(point)) and self.hit(point.x, point.y) == HTMAXBUTTON

    def set_button_state(self, hot, pressed=False):
        if hot != self.hot:
            self.hot = hot
            self.window.setProperty('captionMaxHovered', hot)
        if pressed != self.pressed:
            self.pressed = pressed
            self.window.setProperty('captionMaxPressed', pressed)

    def finish_press(self, activate=False):
        self.captured = False
        if get_capture() == self.handle:
            release_capture()
        self.set_button_state(False)
        if activate:
            self.toggle_maximize()

    def minimize(self):
        post_message(self.handle, WM_SYSCOMMAND, SC_MINIMIZE, 0)

    def toggle_maximize(self):
        post_message(self.handle, WM_SYSCOMMAND, SC_RESTORE if zoomed(self.handle) else SC_MAXIMIZE, 0)

    def close(self):
        post_message(self.handle, WM_SYSCOMMAND, SC_CLOSE, 0)

    def dispatch(self, handle, message, wparam, lparam, subclass, reference):
        try:
            if message == WM_NCDESTROY:
                remove_subclass(handle, self.callback, subclass)
                self.instances.pop(handle, None)
            elif message == WM_NCCALCSIZE:
                if zoomed(handle) and self.window.visibility() != QWindow.Visibility.FullScreen:
                    fit_maximized(wt.RECT.from_address(lparam))
                return 0
            elif message == WM_NCHITTEST:
                return self.hit(*coordinates(lparam))
            elif message == WM_NCMOUSEMOVE:
                self.set_button_state(wparam == HTMAXBUTTON)
                if self.hot:
                    info = TrackMouseEventInfo(ct.sizeof(TrackMouseEventInfo), 0x12, handle, 0)
                    track_mouse(ct.byref(info))
            elif message == WM_NCMOUSELEAVE and not self.captured:
                self.set_button_state(False)
            elif message == WM_NCLBUTTONDBLCLK and wparam == HTCAPTION:
                self.toggle_maximize()
                return 0
            elif message in (WM_NCLBUTTONDOWN, WM_NCLBUTTONDBLCLK) and wparam == HTMAXBUTTON:
                set_capture(handle)
                if get_capture() == handle:
                    self.captured = True
                    self.set_button_state(True, True)
                    return 0
            elif self.captured:
                if message in (WM_LBUTTONUP, WM_NCLBUTTONUP):
                    self.finish_press(self.cursor_over_max())
                    return 0
                if message == WM_MOUSEMOVE:
                    inside = self.cursor_over_max()
                    self.set_button_state(inside, inside)
                    return 0
                if message in (WM_CANCELMODE, WM_CAPTURECHANGED):
                    self.finish_press()
        except RuntimeError:
            pass
        except Exception:
            traceback.print_exc()
        return next_subclass(handle, message, wparam, lparam)
