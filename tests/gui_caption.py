import ctypes as ct
from ctypes import wintypes as wt
from pathlib import Path
import sys
import threading
import time

from PySide6.QtCore import QPointF
from PySide6.QtGui import QWindow
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit.app import create_application, create_window
from tests.gui_pours import capture, click_item, find_item
from tests.gui_workspace import ordered_row


def center_of(window, name, api):
    item = find_item(window, name)
    location = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    point = wt.POINT(round(location.x() * window.devicePixelRatio()), round(location.y() * window.devicePixelRatio()))
    assert api.client_to_screen(int(window.winId()), ct.byref(point))
    return point.x, point.y


def packed(x, y):
    return (x & 0xFFFF) | ((y & 0xFFFF) << 16)


def native_input(window, api, output):
    handle = int(window.winId())
    window.requestActivate()
    assert QTest.qWaitForWindowActive(window, 1500)
    old_pointer = wt.POINT()
    api.cursor_position(ct.byref(old_pointer))
    point = center_of(window, 'captionMaximize', api)

    def move(target):
        assert api.foreground() == handle and api.window_at(wt.POINT(*target)) == handle, (target, api.foreground(), handle)
        assert api.set_cursor(*target)

    move(point)
    QTest.qWait(125)
    assert window.property('captionMaxHovered')
    api.mouse_event(2, 0, 0, 0, 0)
    try:
        QTest.qWait(120)
        assert window.property('captionMaxPressed')
    finally:
        api.mouse_event(4, 0, 0, 0, 0)
    QTest.qWait(450)
    assert api.zoomed(handle)
    api.post_message(handle, api.WM_SYSCOMMAND, api.SC_RESTORE, 0)
    QTest.qWait(510)
    assert not api.zoomed(handle)

    start = center_of(window, 'captionDragGap', api)
    previous = window.geometry()
    errors = []

    def drag():
        try:
            move(start)
            api.mouse_event(2, 0, 0, 0, 0)
            try:
                for step in range(1, 9):
                    time.sleep(0.035)
                    assert api.foreground() == handle
                    api.set_cursor(start[0] + 8 * step, start[1] + 5 * step)
            finally:
                api.mouse_event(4, 0, 0, 0, 0)
        except Exception as error:
            errors.append(error)

    worker = threading.Thread(target=drag, daemon=True)
    worker.start()
    QTest.qWait(820)
    worker.join(1)
    assert not worker.is_alive() and not errors, errors
    moved = window.geometry()
    assert moved.topLeft() != previous.topLeft() and moved.size() == previous.size(), (moved, previous)
    capture(window, output, 'dragged-caption.png')
    pointer = wt.POINT()
    if api.cursor_position(ct.byref(pointer)) and (pointer.x, pointer.y) == (start[0] + 64, start[1] + 40):
        api.set_cursor(old_pointer.x, old_pointer.y)


def run(output=None, pointer=False):
    if sys.platform != 'win32':
        print('Windows caption test skipped on this platform.')
        return
    from gencircuit import winframe as api

    api.send = api.bind(api.USER, 'SendMessageW', wt.LPARAM, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
    api.client_to_screen = api.bind(api.USER, 'ClientToScreen', wt.BOOL, wt.HWND, ct.POINTER(wt.POINT))
    is_iconic = api.bind(api.USER, 'IsIconic', wt.BOOL, wt.HWND)
    if pointer:
        api.foreground = api.bind(api.USER, 'GetForegroundWindow', wt.HWND)
        api.window_at = api.bind(api.USER, 'WindowFromPoint', wt.HWND, wt.POINT)
        api.set_cursor = api.bind(api.USER, 'SetCursorPos', wt.BOOL, ct.c_int, ct.c_int)
        api.mouse_event = api.bind(api.USER, 'mouse_event', None, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, ct.c_size_t)

    app = create_application()
    engine, editor = create_window(demo=True)
    window = engine.rootObjects()[0]
    assert QTest.qWaitForWindowExposed(window, 4000)
    assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
    assert window.property('customCaption')
    QTest.qWait(160)
    handle = int(window.winId())
    assert api.get_style(handle, -16) & api.NORMAL_STYLE == api.NORMAL_STYLE

    def hit(x, y):
        return api.send(handle, api.WM_NCHITTEST, 0, packed(x, y))

    def check_client_size():
        client = wt.RECT()
        assert api.get_client(handle, ct.byref(client))
        ratio = window.devicePixelRatio()
        assert abs(client.right - window.width() * ratio) <= 1
        assert abs(client.bottom - window.height() * ratio) <= 1
        return window.geometry()

    normal = check_client_size()
    assert (normal.width(), normal.height()) == (1420, 900)
    ordered_row(window, ['menu-文件', 'menu-编辑', 'menu-帮助', 'captionMinimize', 'captionMaximize', 'captionClose'])
    for name, expected in [('captionDragBrand', api.HTCAPTION), ('captionDragGap', api.HTCAPTION), ('menu-文件', api.HTCLIENT),
                           ('captionMinimize', api.HTCLIENT), ('captionMaximize', api.HTMAXBUTTON), ('captionClose', api.HTCLIENT)]:
        assert hit(*center_of(window, name, api)) == expected, name
    frame = wt.RECT()
    assert api.get_rect(handle, ct.byref(frame))
    assert hit(frame.left + 2, frame.top + 2) == api.HTTOPLEFT
    assert hit(frame.right - 2, frame.bottom - 2) == api.HTBOTTOMRIGHT
    assert hit(frame.left + 2, (frame.top + frame.bottom) // 2) == api.HTLEFT
    capture(window, output, 'custom-caption.png')

    click_item(window, 'captionMaximize')
    QTest.qWait(340)
    assert api.zoomed(handle) and window.visibility() == QWindow.Visibility.Maximized
    assert check_client_size().size() == window.screen().availableGeometry().size()
    assert hit(*center_of(window, 'captionMaximize', api)) == api.HTMAXBUTTON
    capture(window, output, 'maximized-caption.png')
    click_item(window, 'captionMaximize')
    QTest.qWait(335)
    assert not api.zoomed(handle) and check_client_size() == normal
    brand = packed(*center_of(window, 'captionDragBrand', api))
    api.post_message(handle, api.WM_NCLBUTTONDBLCLK, api.HTCAPTION, brand)
    QTest.qWait(380)
    assert api.zoomed(handle)
    click_item(window, 'captionMinimize')
    QTest.qWait(275)
    assert is_iconic(handle) and window.visibility() == QWindow.Visibility.Minimized
    api.post_message(handle, api.WM_SYSCOMMAND, api.SC_RESTORE, 0)
    QTest.qWait(370)
    assert not is_iconic(handle) and api.zoomed(handle)
    click_item(window, 'captionMaximize')
    QTest.qWait(340)
    assert check_client_size() == normal

    if pointer:
        native_input(window, api, output)
    window.resize(1000, 660)
    QTest.qWait(140)
    assert check_client_size().width() == 1000
    click_item(window, 'pcbTab')
    click_item(window, 'menu-编辑')
    assert find_item(window, 'editFindMenu').isVisible()
    from PySide6.QtCore import Qt

    QTest.keyClick(window, Qt.Key.Key_Escape)
    QTest.qWait(90)
    ordered_row(window, ['menu-设计', 'menu-布线', 'menu-帮助', 'captionMinimize', 'captionMaximize', 'captionClose'])
    capture(window, output, 'narrow-pcb-caption.png')

    assert editor.commit([{'op': 'project.rename', 'name': '未保存的窗口测试'}])
    click_item(window, 'captionClose')
    click_item(window, 'discardCancel')
    assert window.isVisible() and editor.dirty
    click_item(window, 'captionClose')
    click_item(window, 'discardConfirm')
    assert not window.isVisible()
    app.processEvents()
    print(f'Windows caption: normal/maximized geometry, native buttons, resize hit zones, dirty close, compact layout and OpenGL passed (pointer={pointer}).', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/window-chrome'), '--pointer' in sys.argv)
