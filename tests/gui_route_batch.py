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
from tests.test_route_batch import four_layer, loop_board
from tests.test_specctra import SpecctraTests


KEY = Qt.Key
CTRL = Qt.KeyboardModifier.ControlModifier
SHIFT = Qt.KeyboardModifier.ShiftModifier


def select_from_combo(window, name, index):
    item = find_item(window, name)
    click_item(window, name)
    key(window, KEY.Key_Home)
    for _ in range(index):
        key(window, KEY.Key_Down)
    key(window, KEY.Key_Enter)
    assert item.property('currentIndex') == index, name


def clear_menu(window, scope, context=False):
    if not context:
        click_item(window, 'menu-布线')
    prefix = 'clearRoutingContext' if context else 'clearRoutingMenu'
    click_item(window, prefix + 'Entry')
    click_item(window, prefix + '-' + scope)


def verify(directory, output):
    path = directory / 'routing.gcp'
    original, _ = storage.save(path, four_layer())
    loop_path = directory / 'loop.gcp'
    old_loop, _ = storage.save(loop_path, loop_board())
    preferences = QSettings(str(directory / 'workbench.ini'), QSettings.Format.IniFormat)
    engine, editor = create_window(path, settings=preferences)
    window = engine.rootObjects()[0]
    canvas = window.findChild(DesignCanvas, 'designCanvas')
    assert QTest.qWaitForWindowExposed(window, 4000)
    assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
    window.resize(1380, 840)
    QTest.qWait(180)
    assert not exists(window, 'menu-布线')
    ordered_row(window, ['menu-放置', 'menu-设计', 'menu-布局', 'menu-工具'])
    dsn_path, ses_path = directory / 'routing.dsn', directory / 'routing.ses'
    assert editor.exportProject('dsn', QUrl.fromLocalFile(str(dsn_path)))
    assert dsn_path.read_text(encoding='utf-8').startswith('(pcb routing\n')
    ses_path.write_text(SpecctraTests().session(editor.doc, dsn_path.name), encoding='utf-8')
    assert editor.importRouteSession(QUrl.fromLocalFile(str(ses_path)))
    assert len(editor.doc['pcb']['tracks']) == len(editor.doc['pcb']['vias']) == 1
    editor.undo()
    assert editor.doc == original
    click_item(window, 'pcbTab')
    ordered_row(window, ['menu-设计', 'menu-布线', 'menu-布局', 'menu-工具'])
    click_item(window, 'menu-布线')
    items = ['tunePairMenu', 'exportDsnMenu', 'importSesMenu', 'pcbFanoutMenu', 'routeModeMenuEntry', 'routeWidthRulesMenu', 'removeLoopMenu', 'clearRoutingMenuEntry']
    heights = [find_item(window, name).y() for name in items]
    assert heights == sorted(set(heights)), heights
    capture(window, output, '01-menu.png')
    click_item(window, 'pcbFanoutMenu')
    batch = canvas.routeBatch
    assert batch.active and batch.selectedPads == 0
    assert not find_item(window, 'fanoutApply').isEnabled()
    click_world(window, canvas, (8, 10))
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, SHIFT, at_pixel(canvas, (8, 18)), 30)
    QTest.qWait(100)
    assert batch.selectedPads == 2, editor.selection
    select_from_combo(window, 'fanoutType', 5)
    click_item(window, 'fanoutGapMode')
    click_item(window, 'fanoutBlind')
    select_from_combo(window, 'fanoutSpan', 0)
    click_item(window, 'fanoutPreview')
    assert batch.report['accepted'] == 2 and not batch.report['applied'] and editor.doc == original, batch.report
    assert len(canvas.snapshot['routing']['plan'].vias) == 2
    capture(window, output, '02-blind-fanout-preview.png')
    click_item(window, 'fanoutApply')
    added = editor.doc
    assert batch.report['applied'] and len(added['pcb']['vias']) == 2, batch.report
    assert [via['span'] for via in added['pcb']['vias']] == [['F.Cu', 'In1.Cu']] * 2
    assert added['pcb']['tracks'][0]['points'] == [[8, 10], [9.300003, 10]]
    key(window, KEY.Key_Z, CTRL)
    assert editor.doc == original and not editor.canUndo, (editor.notice, canvas.hasActiveFocus(), window.activeFocusItem(), len(editor.undo_stack))
    key(window, KEY.Key_Y, CTRL)
    assert editor.doc == added
    click_item(window, 'fanoutRemoveMode')
    click_item(window, 'fanoutPickPads')
    assert batch.picking and batch.selectedPads == 0
    click_world(window, canvas, (8, 18))
    assert batch.selectedPads == 1 and batch.selection == (('J3', '1'),)
    click_item(window, 'fanoutPreview')
    assert batch.report['accepted'] == 1 and batch.report['removing']
    assert canvas.snapshot['routing']['plan'].removed_vias == ['V2']
    capture(window, output, '03-remove-one-fanout.png')
    click_item(window, 'fanoutApply')
    assert [via['id'] for via in editor.doc['pcb']['vias']] == ['V1']
    key(window, KEY.Key_Escape)
    assert not batch.active and canvas.hasActiveFocus()

    right_click(window, at_pixel(canvas, (9.15, 10)))
    assert editor.selected is not None and editor.selected[0] in ('track', 'via'), editor.selection
    clear_menu(window, 'connection', context=True)
    assert editor.doc['pcb']['tracks'] == editor.doc['pcb']['vias'] == []
    key(window, KEY.Key_Z, CTRL)
    clear_menu(window, 'all')
    assert batch.report['tracks'] == 1 and batch.report['vias'] == 1
    capture(window, output, '04-clear-all-confirmation.png')
    click_item(window, 'clearRoutingCancel')
    assert len(editor.doc['pcb']['tracks']) == 1
    clear_menu(window, 'all')
    click_item(window, 'clearRoutingConfirm')
    assert editor.doc == original
    key(window, KEY.Key_S, CTRL)

    assert editor.openProject(QUrl.fromLocalFile(str(loop_path)))
    if editor.view != 'pcb':
        click_item(window, 'pcbTab')
    menu(window, '布线', 'removeLoopMenu')
    assert not editor.removeRouteLoop
    key(window, KEY.Key_W)
    assert editor.activeTool == 'route'
    click_item(window, 'removeLoopInspector')
    assert editor.removeRouteLoop
    click_world(window, canvas, (8, 12))
    cursor(window, canvas, (34, 12))
    plan = canvas.snapshot['routing']['plan']
    assert plan.removed_vias == ['LeftVia', 'RightVia'] and canvas.routingInfo['ready'], canvas.routingInfo
    right_click(window, at_pixel(canvas, (34, 12)))
    click_item(window, 'removeLoopContext')
    assert not editor.removeRouteLoop and not canvas.snapshot['routing']['plan'].removed_vias
    right_click(window, at_pixel(canvas, (34, 12)))
    click_item(window, 'removeLoopContext')
    assert editor.removeRouteLoop and preferences.value('pcb-routing/remove-loop', type=bool)
    cursor(window, canvas, (34, 12))
    assert canvas.snapshot['routing']['plan'].removed_vias == ['LeftVia', 'RightVia']
    capture(window, output, '05-replace-loop.png')
    click_world(window, canvas, (34, 12))
    assert [item['id'] for item in editor.doc['pcb']['vias']] == ['FreeVia']
    assert len(editor.doc['pcb']['tracks']) == 1 and not editor.drc
    key(window, KEY.Key_Z, CTRL)
    assert editor.doc == old_loop
    key(window, KEY.Key_Y, CTRL)
    key(window, KEY.Key_S, CTRL)
    saved, _ = storage.load(loop_path)
    assert saved == editor.doc and len(saved['pcb']['tracks']) == 1

    window.resize(1000, 685)
    QTest.qWait(140)
    menu(window, '布线', 'pcbFanoutMenu')
    assert batch.active
    capture(window, output, '06-narrow-fanout.png')
    click_item(window, 'schematicTab')
    assert not batch.active
    ordered_row(window, ['editRedo', 'arrayButton', 'similarButton', 'filterButton', 'findButton', 'tool-wire', 'pdfButton'])
    capture(window, output, '07-narrow-schematic.png')
    window.close()


def run(output=None):
    warnings = []
    app = create_application()
    qInstallMessageHandler(lambda mode, context, message: warnings.append(message))
    try:
        with TemporaryDirectory() as directory:
            verify(Path(directory), output)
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
    print('GUI: menu order, modeless fanout, pad picking, blind vias, clear scopes, loop toggle, undo, reopen and narrow viewport verified.')


if __name__ == '__main__':
    run(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
