import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PySide6.QtCore import QPointF, QSettings, Qt, qInstallMessageHandler
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import project, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from tests.gui_pours import click_item, find_item, key
from tests.test_autoroute import pads_board


CTRL = Qt.KeyboardModifier.ControlModifier
KEY = Qt.Key


def click_world(window, canvas, at, button=Qt.MouseButton.LeftButton):
    position = canvas.mapToScene(QPointF(*canvas.screen(at))).toPoint()
    QTest.mouseClick(window, button, Qt.KeyboardModifier.NoModifier, position, 30)
    QTest.qWait(80)


def drag_world(window, canvas, first, second):
    start = canvas.mapToScene(QPointF(*canvas.screen(first))).toPoint()
    end = canvas.mapToScene(QPointF(*canvas.screen(second))).toPoint()
    QTest.mousePress(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start, 25)
    QTest.mouseMove(window, end, 45)
    QTest.mouseRelease(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end, 25)
    QTest.qWait(100)


def open_sketch(window):
    click_item(window, 'menu-布线')
    click_item(window, 'sketchAutoRouteMenu')
    assert find_item(window, 'pcbSketchRouteDialog').property('visible')


def draw_selected(window, canvas, at_y):
    drag_world(window, canvas, (7, at_y - 0.3), (35, at_y + 0.3))
    points = (16, at_y + 4), (26, at_y + 4), (30, at_y + 2)
    for at in points:
        click_world(window, canvas, at)
    assert canvas.sketchRoute.report['canApply'], canvas.sketchRoute.report
    assert canvas.snapshot['routing']['plan'].tracks
    key(window, KEY.Key_Backspace)
    assert canvas.sketchRoute.report['guidePoints'] == 2, canvas.sketchRoute.report
    assert canvas.sketchRoute.report['canApply'], canvas.sketchRoute.report


def verify(directory):
    path = directory / 'sketch-route.gcp'
    original, _ = storage.save(path, pads_board())
    settings = QSettings(str(directory / 'sketch-route.ini'), QSettings.Format.IniFormat)
    engine, editor = create_window(path, settings=settings)
    window = engine.rootObjects()[0]
    canvas = window.findChild(DesignCanvas, 'designCanvas')
    assert QTest.qWaitForWindowExposed(window, 4000)
    window.resize(1280, 805)
    QTest.qWait(150)
    assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
    click_item(window, 'pcbTab')
    assert len(editor.airwires) == 2

    open_sketch(window)
    tool = canvas.sketchRoute
    assert tool.active and tool.report['phase'] == 'select'
    draw_selected(window, canvas, 12)
    assert tool.report['selected'] == 1
    click_world(window, canvas, (31, 15), Qt.MouseButton.RightButton)
    assert tool.report['applied'] and tool.report['routed'] == 1, tool.report
    assert [track['net'] for track in editor.doc['pcb']['tracks']] == ['SIG']
    assert not any(issue['code'] in ('short', 'clearance') for issue in project.check(editor.doc, 'pcb')['pcb'])
    click_item(window, 'sketchRouteClose')
    key(window, KEY.Key_Z, CTRL)
    assert editor.doc['pcb'] == original['pcb']
    key(window, KEY.Key_Y, CTRL)
    assert [track['net'] for track in editor.doc['pcb']['tracks']] == ['SIG']

    open_sketch(window)
    draw_selected(window, canvas, 22)
    click_item(window, 'sketchRouteApply')
    assert tool.report['applied'] and tool.report['routed'] == 1, tool.report
    assert {track['net'] for track in editor.doc['pcb']['tracks']} == {'SIG', 'AUX'}
    assert project.check(editor.doc, 'all') == {'schematic': [], 'pcb': []}
    click_item(window, 'sketchRouteClose')
    key(window, KEY.Key_S, CTRL)
    saved, _ = storage.load(path)
    assert json.dumps(saved['pcb'], sort_keys=True) == json.dumps(editor.doc['pcb'], sort_keys=True)
    assert not editor.airwires
    window.close()


def run():
    warnings = []
    app = create_application()
    qInstallMessageHandler(lambda mode, context, message: warnings.append(message))
    try:
        with TemporaryDirectory() as directory:
            verify(Path(directory))
            app.processEvents()
    except Exception:
        for message in warnings:
            print(message, file=sys.stderr)
        raise
    finally:
        qInstallMessageHandler(None)
    failures = [message for message in warnings if any(fragment in message for fragment in
                ('Traceback', 'TypeError:', 'ReferenceError:', 'Binding loop', 'Unable to assign'))]
    assert not failures, failures
    print('GUI: sketch-routing menu, marquee selection, guide editing, undo, routed vias, DRC, save and reopen passed.')


if __name__ == '__main__':
    run()
