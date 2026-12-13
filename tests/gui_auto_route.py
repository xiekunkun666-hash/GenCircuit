import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PySide6.QtCore import QSettings, Qt, qInstallMessageHandler
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import project, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from tests.gui_pours import click_item, find_item, key
from tests.test_autoroute import pads_board


CTRL = Qt.KeyboardModifier.ControlModifier
KEY = Qt.Key


def verify(directory):
    path = directory / 'autoroute.gcp'
    original, _ = storage.save(path, pads_board(split_layers=True))
    settings = QSettings(str(directory / 'autoroute.ini'), QSettings.Format.IniFormat)
    engine, editor = create_window(path, settings=settings)
    window = engine.rootObjects()[0]
    canvas = window.findChild(DesignCanvas, 'designCanvas')
    assert QTest.qWaitForWindowExposed(window, 4000)
    assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
    window.resize(1280, 805)
    QTest.qWait(150)
    click_item(window, 'pcbTab')
    editor.focusNet('SIG')
    click_item(window, 'menu-布线')
    assert find_item(window, 'autoRouteMenuEntry')
    click_item(window, 'autoRouteMenuEntry')
    click_item(window, 'autoRouteSelectedMenu')
    tool = canvas.autoRoute
    click_item(window, 'autoRoutePreview')
    assert tool.report['routed'] == 0 and tool.report['remaining'] == 1, tool.report
    assert not find_item(window, 'autoRouteApply').isEnabled()
    click_item(window, 'autoRouteAllowVias')
    click_item(window, 'autoRoutePreview')
    assert tool.report['routed'] == 1 and tool.report['vias'] == 1 and tool.report['remaining'] == 0, tool.report
    click_item(window, 'autoRouteApply')
    assert [track['net'] for track in editor.doc['pcb']['tracks']] == ['SIG']
    assert len(editor.doc['pcb']['vias']) == 1
    click_item(window, 'autoRouteClose')
    key(window, KEY.Key_Z, CTRL)
    assert editor.doc['pcb'] == original['pcb']

    click_item(window, 'menu-布线')
    click_item(window, 'autoRouteMenuEntry')
    click_item(window, 'autoRouteAllMenu')
    tool = canvas.autoRoute
    assert tool.active and find_item(window, 'pcbAutoRouteDialog').property('visible')
    assert not find_item(window, 'autoRouteApply').isEnabled()
    click_item(window, 'autoRoutePreview')
    report = tool.report
    assert report['routed'] == 2 and report['vias'] == 1 and report['remaining'] == 0 and report['canApply'], report
    overlay = canvas.snapshot['routing']['plan']
    assert len(overlay.tracks) == 2 and len(overlay.vias) == 1
    assert find_item(window, 'autoRouteApply').isEnabled()
    click_item(window, 'autoRouteApply')
    assert tool.report['applied'] and len(editor.doc['pcb']['tracks']) == 2 and len(editor.doc['pcb']['vias']) == 1, tool.report
    assert project.check(editor.doc, 'all') == {'schematic': [], 'pcb': []}
    click_item(window, 'autoRouteClose')
    key(window, KEY.Key_Z, CTRL)
    assert editor.doc['pcb'] == original['pcb'] and not editor.canUndo
    key(window, KEY.Key_Y, CTRL)
    assert len(editor.doc['pcb']['tracks']) == 2 and len(editor.doc['pcb']['vias']) == 1
    key(window, KEY.Key_S, CTRL)
    saved, _ = storage.load(path)
    assert json.dumps(saved['pcb'], sort_keys=True) == json.dumps(editor.doc['pcb'], sort_keys=True)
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
    print('GUI: auto-route menu, settings dialog, preview overlay, apply, DRC, undo, redo, and save verified.')


if __name__ == '__main__':
    run()
