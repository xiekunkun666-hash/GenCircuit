from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PySide6.QtCore import QObject, QSettings, Qt, QUrl, qInstallMessageHandler
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import network_marks, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from tests.gui_library import choose, type_text
from tests.gui_pours import capture, click_item, click_world, find_item, key
from tests.gui_schematic_editing import at_pixel, cursor
from tests.gui_schematic_networks import menu
from tests.gui_sheets import right_click
from tests.gui_workspace import exists, frame, ordered_row
from tests.test_routing import unrouted


KEY = Qt.Key
CTRL = Qt.KeyboardModifier.ControlModifier
ALT = Qt.KeyboardModifier.AltModifier
SHIFT = Qt.KeyboardModifier.ShiftModifier
KEYPAD = Qt.KeyboardModifier.KeypadModifier


def verify(directory, output):
    path = directory / 'diff-route.gcp'
    initial, _ = storage.save(path, unrouted())
    engine, editor = create_window(path, settings=QSettings(str(directory / 'routing.ini'), QSettings.Format.IniFormat))
    window = engine.rootObjects()[0]
    canvas = window.findChild(DesignCanvas, 'designCanvas')
    assert QTest.qWaitForWindowExposed(window, 4000)
    assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
    window.resize(1280, 805)
    QTest.qWait(155)
    assert not exists(window, 'tool-route-diff') and not exists(window, 'routingHint')
    click_item(window, 'pcbTab')
    ordered_row(window, ['tool-route', 'tool-stretch', 'tool-route-diff', 'tool-tune', 'tool-tune-diff', 'routeAngle'])
    click_item(window, 'menu-布线')
    names = ('routeSingleMenu', 'routeStretchMenu', 'routePairMenu', 'tuneSingleMenu', 'tunePairMenu',
             'routeModeMenuEntry', 'routeAngleMenuEntry', 'routeWidthRulesMenu')
    vertical = [frame(window, name)[1] for name in names]
    assert vertical == sorted(set(vertical))
    capture(window, output, '01-routing-menu.png')
    click_item(window, 'routeWidthRulesMenu')
    assert find_item(window, 'boardDiffWidth').property('text') == '0.38'
    type_text(window, 'boardDiffWidth', '0.76')
    click_item(window, 'boardRulesApply')
    assert '差分线宽' in find_item(window, 'boardRulesError').property('text')
    click_item(window, 'boardRulesCancel')

    key(window, KEY.Key_D, ALT)
    assert editor.tool == 'route-diff', editor.tool
    assert editor.commit([{'op': 'keepout.add', 'id': 'RouteBlock', 'layers': ['F.Cu'], 'blocks': ['track'],
                           'shape': {'type': 'rect', 'bounds': [17, 13, 20, 15]}}])
    blocked = editor.doc
    click_world(window, canvas, (8, 10))
    cursor(window, canvas, (24, 14))
    assert not canvas.routingInfo['ready'] and 'RouteBlock' in canvas.routingInfo['error']
    key(window, KEY.Key_Return)
    assert editor.doc == blocked
    key(window, KEY.Key_Escape)
    key(window, KEY.Key_Z, CTRL)
    assert editor.doc == initial
    click_world(window, canvas, (8, 10))
    assert canvas.routingInfo['active'], canvas.routingInfo
    cursor(window, canvas, (19, 14))
    assert canvas.routingInfo['ready'] and set(row['net'] for row in canvas.routingInfo['metrics']) == {'DATA_P', 'DATA_N'}
    assert find_item(window, 'routingHintDelta').property('text').endswith('0.000 mm')
    capture(window, output, '02-differential-preview.png')

    cursor(window, canvas, (25, 20))
    assert canvas.routingInfo['ready'], (canvas.routingInfo, canvas._routing.cursor)
    before = canvas.snapshot['routing']['plan'].tracks[0]['points']
    key(window, KEY.Key_Space)
    assert canvas.routingInfo['ready'], canvas.routingInfo
    assert canvas.snapshot['routing']['plan'].tracks[0]['points'] != before
    key(window, KEY.Key_Space)
    cursor(window, canvas, (32, 14))
    key(window, KEY.Key_B)
    assert editor.active_layer == 'B.Cu' and canvas.routingInfo['active']
    assert len(canvas.snapshot['routing']['plan'].vias) == 2 and editor.doc == initial
    capture(window, output, '03-paired-via-preview.png')
    key(window, KEY.Key_Backspace)
    assert editor.active_layer == 'F.Cu' and canvas.routingInfo['active']
    key(window, KEY.Key_V)
    assert editor.active_layer == 'B.Cu'
    click_world(window, canvas, (42, 10))
    pcb = editor.doc['pcb']
    assert len(pcb['tracks']) == 4 and len(pcb['vias']) == 2, editor.notice
    assert not editor.drc and not canvas.routingInfo['active'], editor.drc
    key(window, KEY.Key_Z, CTRL)
    assert editor.doc == initial
    key(window, KEY.Key_Y, CTRL)
    assert editor.doc['pcb'] == pcb

    key(window, KEY.Key_T)
    assert editor.active_layer == 'F.Cu'
    key(window, KEY.Key_A, SHIFT)
    assert editor.tool == 'tune'
    key(window, KEY.Key_Tab)
    assert exists(window, 'tuningAdd')
    type_text(window, 'tuningAdd', '1/0')
    click_item(window, 'tuningApply')
    assert '四则运算' in find_item(window, 'tuningError').property('text')
    type_text(window, 'tuningAdd', '0.7+0.5')
    choose(window, 'tuningCorners', 1)
    click_item(window, 'tuningApply')
    assert canvas.tuningDraft()['add'] == 1.2 and canvas.tuningDraft()['corner'] == 'square'
    key(window, KEY.Key_Plus, KEYPAD)
    assert canvas.tuningDraft()['spacing'] == .4
    key(window, KEY.Key_Minus, KEYPAD)
    assert canvas.tuningDraft()['spacing'] == .3
    click_world(window, canvas, (14, 13.585))
    cursor(window, canvas, (28, 12))
    assert canvas.routingInfo['ready'], canvas.routingInfo
    key(window, KEY.Key_Return)
    assert any(item['code'] == 'length-group-delta' for item in editor.drc), editor.notice
    after_single = editor.doc
    key(window, KEY.Key_Z, CTRL)
    assert editor.doc['pcb'] == pcb
    key(window, KEY.Key_Y, CTRL)
    assert editor.doc == after_single
    key(window, KEY.Key_Z, CTRL)

    menu(window, '布线', 'tunePairMenu')
    right_click(window, at_pixel(canvas, (18, 12)))
    click_item(window, 'tuningSettingsMenu')
    assert window.findChild(QObject, 'tuningSettingsDialog').property('title') == '差分对等长调节设置'
    type_text(window, 'tuningAdd', '2*2')
    choose(window, 'tuningCorners', 2)
    capture(window, output, '04-tuning-settings.png')
    click_item(window, 'tuningApply')
    old_totals = network_marks.lengths(editor.doc['pcb'])
    click_world(window, canvas, (13.5, 13.585))
    cursor(window, canvas, (29.5, 10.8))
    assert canvas.routingInfo['ready'], canvas.routingInfo
    assert len(canvas.routingInfo['metrics']) == 2
    capture(window, output, '05-snake-preview.png')
    click_world(window, canvas, (29.5, 10.8))
    assert not editor.drc and not editor.erc, (editor.notice, editor.drc, editor.erc)
    totals = network_marks.lengths(editor.doc['pcb'])
    assert all(abs(totals[net] - length - 4) < .0001 for net, length in old_totals.items())
    tuned = editor.doc['pcb']
    key(window, KEY.Key_Z, CTRL)
    assert editor.doc['pcb'] == pcb
    key(window, KEY.Key_Y, CTRL)
    assert editor.doc['pcb'] == tuned
    key(window, KEY.Key_S, CTRL)
    saved, _ = storage.load(path)
    assert saved == editor.doc and saved['revision'] == 2
    assert editor.openProject(QUrl.fromLocalFile(str(path))) and editor.doc == saved and not editor.dirty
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
    print('GUI: menu/toolbar order, OpenGL, pair fanout, via layer keys, single and paired tuning, undo and save verified.')


if __name__ == '__main__':
    run(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
