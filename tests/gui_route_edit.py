from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PySide6.QtCore import QSettings, Qt, QUrl, qInstallMessageHandler
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from tests.gui_pours import capture, click_item, click_world, find_item, key
from tests.gui_schematic_editing import at_pixel, cursor
from tests.gui_schematic_networks import menu
from tests.gui_sheets import right_click
from tests.gui_workspace import exists, ordered_row
from tests.test_route_edit import finger_board


KEY = Qt.Key
CTRL = Qt.KeyboardModifier.ControlModifier
SHIFT = Qt.KeyboardModifier.ShiftModifier


def choose_mode(window, mode, *, canvas=None, at=None):
    if at is None:
        click_item(window, 'menu-布线')
        name = 'routeModeMenu'
    else:
        right_click(window, at_pixel(canvas, at))
        name = 'routeContextMode'
    click_item(window, name + 'Entry')
    assert [find_item(window, name + '-' + value).property('text') for value in ('push', 'block', 'walk', 'ignore')] == ['推挤', '阻挡', '环绕', '忽略']
    click_item(window, name + '-' + mode)


def verify(directory, output):
    path = directory / 'routing-edit.gcp'
    initial, _ = storage.save(path, finger_board())
    preferences = QSettings(str(directory / 'routing.ini'), QSettings.Format.IniFormat)
    engine, editor = create_window(path, settings=preferences)
    window = engine.rootObjects()[0]
    canvas = window.findChild(DesignCanvas, 'designCanvas')
    assert QTest.qWaitForWindowExposed(window, 4000)
    assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
    window.resize(1280, 805)
    QTest.qWait(160)
    assert not exists(window, 'tool-stretch') and not exists(window, 'menu-布线')
    click_item(window, 'pcbTab')
    ordered_row(window, ['tool-route', 'tool-stretch', 'tool-route-diff', 'tool-tune', 'tool-tune-diff', 'routeAngle', 'gerberButton'])
    menu(window, '布线', 'routeStretchMenu')
    assert editor.tool == 'stretch'
    click_item(window, 'tool-route')
    click_world(window, canvas, (8, 10))
    cursor(window, canvas, (32, 10))
    assert canvas.routingInfo['active'] and 'GroundFinger' in canvas.routingInfo['error'], canvas.routingInfo
    stop = canvas.snapshot['routing']['stop']
    assert 17.6 < stop[0] < 17.7 and stop[1] == 10, stop
    capture(window, output, '01-block.png')
    key(window, KEY.Key_Return)
    assert editor.doc == initial and not editor.canUndo

    choose_mode(window, 'walk', canvas=canvas, at=(32, 10))
    assert editor.routeMode == 'walk' and canvas.routingInfo['mode'] == '环绕', canvas.routingInfo
    assert canvas.routingInfo['ready'], canvas.routingInfo
    points = canvas.snapshot['routing']['plan'].tracks[0]['points']
    assert len(points) > 2 and min(value[1] for value in points) < 9.99
    capture(window, output, '02-walk.png')
    key(window, KEY.Key_V)
    assert editor.active_layer == 'B.Cu' and editor.doc == initial
    assert len(canvas.snapshot['routing']['plan'].vias) == 1
    key(window, KEY.Key_Backspace)
    assert editor.active_layer == 'F.Cu' and not canvas.snapshot['routing']['plan'].vias
    key(window, KEY.Key_B)
    click_world(window, canvas, (42, 10))
    assert len(editor.doc['pcb']['tracks']) == 3 and len(editor.doc['pcb']['vias']) == 1, editor.notice
    assert editor.doc['pcb']['tracks'][1]['points'] == points
    assert editor.doc['pcb']['tracks'][0] == initial['pcb']['tracks'][0]
    key(window, KEY.Key_Z, CTRL)
    assert editor.doc == initial and not editor.canUndo

    key(window, KEY.Key_T)
    choose_mode(window, 'ignore')
    canvas.forceActiveFocus()
    click_world(window, canvas, (8, 10))
    cursor(window, canvas, (32, 10))
    assert canvas.routingInfo['ready'] and canvas.routingInfo['mode'] == '忽略'
    QTest.mouseClick(window, Qt.MouseButton.RightButton, CTRL, at_pixel(canvas, (32, 10)), 24)
    QTest.qWait(90)
    assert editor.doc['pcb']['tracks'][-1]['points'] == [[8, 10], [32, 10]]
    assert any(item['code'] == 'clearance' for item in editor.drc)
    key(window, KEY.Key_Z, CTRL)
    assert editor.doc == initial

    choose_mode(window, 'push')
    canvas.forceActiveFocus()
    click_world(window, canvas, (8, 10))
    cursor(window, canvas, (32, 10))
    pushed_preview = canvas.snapshot['routing']['plan'].tracks
    assert canvas.routingInfo['ready'] and pushed_preview[-1]['id'] == 'GroundFinger', canvas.routingInfo
    capture(window, output, '03-push.png')
    key(window, KEY.Key_V)
    click_world(window, canvas, (42, 10))
    pushed = editor.doc
    assert pushed['pcb']['tracks'][0] == pushed_preview[-1]
    assert pushed['pcb']['tracks'][1]['points'] == [[8, 10], [32, 10]]
    assert [item['code'] for item in editor.drc] == ['unrouted'], editor.drc
    key(window, KEY.Key_Z, CTRL)
    assert editor.doc == initial
    key(window, KEY.Key_Y, CTRL)
    assert editor.doc == pushed

    key(window, KEY.Key_T)
    choose_mode(window, 'block')
    canvas.forceActiveFocus()
    key(window, KEY.Key_W, SHIFT)
    assert editor.tool == 'stretch'
    click_world(window, canvas, (21, 10))
    cursor(window, canvas, (21, 8))
    assert canvas.routingInfo['active'] and canvas.routingInfo['ready'], canvas.routingInfo
    capture(window, output, '04-stretch.png')
    click_world(window, canvas, (21, 8))
    changed = editor.doc
    assert editor.item('track', 'T1')['points'] == [[8, 10], [10, 8], [30, 8], [32, 10]], editor.notice
    assert changed['pcb']['vias'] == pushed['pcb']['vias']
    key(window, KEY.Key_Escape)
    assert editor.tool == 'select'
    click_world(window, canvas, (21, 8))
    assert editor.selected == ('track', 'T1')
    cursor(window, canvas, (10, 8))
    assert canvas.routingInfo['handle']
    click_item(window, 'tool-stretch')
    assert canvas.routingInfo['active'] and editor.tool == 'stretch'
    key(window, KEY.Key_Escape)
    key(window, KEY.Key_Escape)
    first, last = at_pixel(canvas, (21, 8)), at_pixel(canvas, (21, 7))
    QTest.mousePress(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, first)
    QTest.qWait(360)
    QTest.mouseMove(window, last, 55)
    QTest.qWait(75)
    assert canvas.routingInfo['ready'] and editor.doc == changed, canvas.routingInfo
    QTest.mouseRelease(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, last)
    QTest.qWait(75)
    assert editor.item('track', 'T1')['points'] != changed['pcb']['tracks'][1]['points']
    key(window, KEY.Key_Z, CTRL)
    assert editor.doc == changed
    key(window, KEY.Key_S, CTRL)
    saved, _ = storage.load(path)
    assert saved == editor.doc and editor.openProject(QUrl.fromLocalFile(str(path))) and editor.doc == saved
    assert preferences.value('pcb-routing/mode') == 'block'

    window.resize(1000, 713)
    QTest.qWait(155)
    if editor.view != 'pcb':
        click_item(window, 'pcbTab')
    ordered_row(window, ['tool-route', 'tool-stretch', 'tool-route-diff', 'routeAngle', 'gerberButton', 'bomButton'])
    capture(window, output, '05-narrow-pcb.png')
    click_item(window, 'schematicTab')
    ordered_row(window, ['editRedo', 'arrayButton', 'similarButton', 'filterButton', 'findButton', 'tool-wire', 'pdfButton'])
    capture(window, output, '06-narrow-schematic.png')
    window.close()


def run(output=None):
    messages = []
    app = create_application()
    qInstallMessageHandler(lambda mode, context, message: messages.append(message))
    try:
        with TemporaryDirectory() as directory:
            verify(Path(directory), output)
            app.processEvents()
    finally:
        qInstallMessageHandler(None)
    failures = [message for message in messages if any(fragment in message for fragment in
                ('Traceback', 'TypeError:', 'ReferenceError:', 'Binding loop', 'Unable to assign'))]
    assert not failures, failures
    print('GUI: block, walk, push, atomic via placement, stretch click/drag, toolbar order, undo and reopen verified in Windows/OpenGL.')


if __name__ == '__main__':
    run(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
