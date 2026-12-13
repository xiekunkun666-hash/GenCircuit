from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PySide6.QtCore import QCoreApplication, QMetaObject, QObject, QPointF, QSettings, Qt, QUrl, qInstallMessageHandler
from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import project, reuse, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from tests.gui_library import pick_menu_text, type_text
from tests.gui_pours import capture, click_item, find_item, key
from tests.gui_schematic_networks import menu
from tests.gui_layout_clipboard import click_at, move_at, world_position
from tests.gui_workspace import exists, frame
from tests.test_reuse import source_board


KEY = Qt.Key
CTRL = Qt.KeyboardModifier.ControlModifier


def window_for(target, settings):
    engine, editor = create_window(target, settings=settings)
    assert engine.rootObjects()
    window = engine.rootObjects()[0]
    assert QTest.qWaitForWindowExposed(window, 4000)
    assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
    window.resize(1330, 790)
    QTest.qWait(175)
    return engine, window, editor, window.findChild(DesignCanvas, 'designCanvas')


def choose_file(app, window, control, title, path, *, opening=False):
    chooser = window.findChild(QObject, control)
    assert chooser.property('visible')
    file_window = next((item for item in app.topLevelWindows() if isinstance(item, QQuickWindow)
                        and item.isVisible() and item.title() == title), window)
    try:
        if opening:
            QTest.qWait(160)
            row = find_item(file_window, 'fileDialogDelegate0')
            pos = row.mapToScene(QPointF(row.width() / 2, row.height() / 2)).toPoint()
            QTest.mouseDClick(file_window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos, 40)
        else:
            type_text(file_window, 'fileNameTextField', path.name, True)
    except AssertionError:
        QMetaObject.invokeMethod(chooser, 'close')
        raise
    assert QTest.qWaitForWindowActive(window, 3000)
    QTest.qWait(150)
    assert not chooser.property('visible')


def verify(app, folder, output):
    source = folder / 'source.gcp'
    target = folder / 'target.gcp'
    module = folder / 'filter.gcm'
    settings = QSettings(str(folder / 'modules.ini'), QSettings.Format.IniFormat)
    storage.save(source, source_board())
    initial, _ = storage.save(target, project.apply(project.blank('模块复用控制板'), [
        {'op': 'sheet.update', 'id': 'P1', 'name': '控制板'},
        {'op': 'keepout.add', 'id': 'NoCopper', 'blocks': ['track', 'via'],
         'shape': {'type': 'rect', 'bounds': [17, 14, 22, 21]}},
    ]))
    source_engine, window, editor, _ = window_for(source, settings)
    observer = window.findChild(QObject, 'reuseModuleSaveDialog')
    observer.setProperty('currentFolder', QUrl.fromLocalFile(str(folder)))
    click_item(window, 'menu-文件')
    pick_menu_text(window, '另存为')
    click_item(window, 'saveReuseModuleMenu')
    assert find_item(window, 'reuseDialogName').property('text') == 'RC 电源滤波'
    type_text(window, 'reuseDialogName', '双面 RC 滤波模块')
    click_item(window, 'reuseDialogWithPcb')
    capture(window, output, '01-save-reusable-module.png')
    click_item(window, 'reuseDialogConfirm')
    choose_file(app, window, 'reuseModuleSaveDialog', '复用模块另存为', module)
    assert module.is_file() and reuse.info(reuse.load(module))['tracks'] == 3
    assert exists(window, 'moduleLibrarySearch') and editor.reuseModules[0]['name'] == '双面 RC 滤波模块'
    rows = frame(window, 'moduleLibraryRows')
    details = frame(window, 'moduleLibraryDetails')
    assert rows[2] > 500 and rows[3] > 65 and details[0] >= rows[0] + rows[2], (rows, details)
    capture(window, output, '02-module-library.png')
    window.close()
    app.processEvents()
    del source_engine

    target_engine, window, editor, canvas = window_for(target, settings)
    assert editor.reuseModules[0]['path'] == str(module)
    click_item(window, 'menu-放置')
    assert frame(window, 'placePartShield')[1] < frame(window, 'placeBlockMenu')[1] < frame(window, 'placePolylineMenu')[1]
    click_item(window, 'placeBlockMenu')
    type_text(window, 'reuseDialogName', '温度通道')
    click_item(window, 'reuseDialogConfirm')
    move_at(window, canvas, (0, 0))
    assert canvas.snapshot['block_ghost']['page']['name'] == '温度通道'
    click_at(window, canvas, (0, 0))
    assert editor.selected == ('block', 'Block1') and editor.get_sheet('P2')['name'] == '温度通道'
    QTest.mouseDClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, world_position(canvas, (60, 25)), 30)
    QTest.qWait(130)
    assert editor.sheet_id == 'P2'
    click_item(window, 'schematicTab')
    key(window, KEY.Key_Z, CTRL)
    assert editor.doc == initial and editor.sheet_id == 'P1'

    click_item(window, 'tool-part')
    click_item(window, 'moduleLibraryTab')
    type_text(window, 'moduleLibrarySearch', 'MISSING')
    assert not find_item(window, 'placeReuseModule').isEnabled()
    type_text(window, 'moduleLibrarySearch', 'VOUT')
    assert find_item(window, 'placeReuseModule').isEnabled()
    click_item(window, 'removeReuseModule')
    assert not editor.reuseModules and module.is_file()
    selector = window.findChild(QObject, 'reuseModuleOpenDialog')
    selector.setProperty('currentFolder', QUrl.fromLocalFile(str(folder)))
    click_item(window, 'importReuseModule')
    choose_file(app, window, 'reuseModuleOpenDialog', '导入复用模块到本地库', module, opening=True)
    assert editor.reuseModules[0]['with_pcb']
    click_item(window, 'placeReuseModule')
    move_at(window, canvas, (-125, -65))
    assert len(canvas.snapshot['block_ghost']['page']['ports']) == 3
    capture(window, output, '03-module-placement.png')
    click_at(window, canvas, (-125, -65))
    key(window, KEY.Key_Escape)
    assert editor.sheetRows[1]['parent'] == 'P1' and editor.sheetRows[2]['parent'] == 'P2'
    assert editor.moduleLayouts[0]['root'] == 'P2' and not editor.moduleLayouts[0]['applied']

    click_item(window, 'pcbTab')
    click_item(window, 'menu-设计')
    assert frame(window, 'syncReverseMenu')[1] < frame(window, 'reusePcbLayoutMenu')[1] < frame(window, 'checkDesignMenu')[1]
    click_item(window, 'reusePcbLayoutMenu')
    click_item(window, 'reuseDialogConfirm')
    assert '导入原理图变更' in find_item(window, 'reuseDialogError').property('text')
    click_item(window, 'reuseDialogCancel')
    menu(window, '设计', 'syncForwardMenu')
    click_item(window, 'syncApply')
    synced = editor.doc
    assert editor.view == 'pcb' and len(editor.places_by_uid) == 2 and not synced['pcb']['tracks']

    menu(window, '设计', 'reusePcbLayoutMenu')
    capture(window, output, '04-reuse-layout-dialog.png')
    click_item(window, 'reuseDialogConfirm')
    click_at(window, canvas, (10, 12))
    assert editor.doc == synced and 'NoCopper' in editor.statusText, (editor.doc == synced, editor.statusText)
    assert find_item(window, 'layoutTransferBanner').property('blocked') and 'NoCopper' in canvas.transferInfo['error']
    key(window, KEY.Key_Escape)
    assert editor.tool == 'select' and editor.doc == synced
    menu(window, '设计', 'reusePcbLayoutMenu')
    click_item(window, 'reuseDialogConfirm')
    move_at(window, canvas, (8, 4))
    assert len(canvas.snapshot['paste_preview'][0]['objects']['track']) == 3 and exists(window, 'layoutTransferBanner')
    capture(window, output, '05-copper-preview.png')
    click_at(window, canvas, (8, 4))
    assert editor.tool == 'select' and editor.moduleLayouts[0]['applied']
    finished = editor.doc
    assert project.check(finished, 'all') == {'schematic': [], 'pcb': []}
    assert len(finished['pcb']['tracks']) == 3 and len(finished['pcb']['vias']) == 1
    capture(window, output, '06-applied-template.png')
    key(window, KEY.Key_Z, CTRL)
    assert editor.doc == synced
    key(window, KEY.Key_Y, CTRL)
    assert editor.doc == finished
    key(window, KEY.Key_S, CTRL)
    saved, _ = storage.load(target)
    assert saved == editor.doc and not editor.dirty
    if output is not None:
        from gencircuit.export import write_gerber
        from gencircuit.paper import write_schematic_pdf

        write_gerber(saved, output / 'reused-filter-gerber.zip', force=True)
        write_schematic_pdf(saved, output / 'reused-filter.pdf')
    window.close()
    app.processEvents()
    del target_engine

    fresh_engine, window, fresh, _ = window_for(target, settings)
    assert fresh.doc == saved and fresh.moduleLayouts[0]['applied'] and len(fresh.reuseModules) == 1
    window.resize(1000, 660)
    click_item(window, 'tool-part')
    click_item(window, 'moduleLibraryTab')
    assert find_item(window, 'placeReuseModule').isEnabled()
    capture(window, output, '07-compact-workspace.png')
    window.close()
    app.processEvents()
    del fresh_engine


def run(output=None):
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    notes = []
    handler = qInstallMessageHandler(lambda level, context, message: notes.append(message))
    app = create_application()
    try:
        with TemporaryDirectory() as folder:
            verify(app, Path(folder), output)
        issues = [issue for issue in notes if any(text in issue for text in ('ReferenceError:', 'TypeError:', 'Binding loop', 'Unable to assign'))]
        assert not issues, issues
    finally:
        qInstallMessageHandler(handler)
    print('GUI: module library, file dialogs, hierarchy, routed PCB placement, undo, file reopen and compact OpenGL workspace verified.')


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None)
