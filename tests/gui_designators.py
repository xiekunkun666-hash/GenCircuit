import csv
from pathlib import Path
import tempfile

from PySide6.QtCore import QCoreApplication, QObject, QUrl, Qt
from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import references, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from tests.gui_library import pick_menu_text, type_text
from tests.gui_pours import capture, click_item, click_world, find_item, key
from tests.test_assembly import sample_project


def designators(window):
    click_item(window, 'menu-设计')
    click_item(window, 'designatorMenu')
    QTest.qWait(110)


def preview_count(window, count):
    QTest.qWait(140)
    text = find_item(window, 'designatorPreviewCount').property('text')
    assert text.startswith(count + ' '), text


def run(output=None):
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    app = create_application()
    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        target = directory / 'designators.gcp'
        original, _ = storage.save(target, sample_project())
        engine, editor = create_window(target)
        window = engine.rootObjects()[0]
        canvas = window.findChild(DesignCanvas, 'designCanvas')
        assert QTest.qWaitForWindowExposed(window, 4000)
        assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL

        designators(window)
        preview_count(window, '0 / 3')
        click_item(window, 'designatorKeepExisting')
        type_text(window, 'designatorStart', '21')
        click_item(window, 'configureDesignatorBom')
        click_item(window, 'bomGroup-footprint')
        click_item(window, 'bomConfirm')
        assert find_item(window, 'designatorBomConsecutive').property('checked')
        preview_count(window, '3 / 3')
        capture(window, output, 'schematic-preview.png')
        click_item(window, 'designatorConfirm')
        assert set(editor.parts_by_ref) == {'R21', 'R22', 'C21'}
        assert {item['ref'] for item in editor.doc['pcb']['placements']} == {'R1', 'R2', 'C1'}
        assert editor.doc['pcb']['tracks'] == original['pcb']['tracks']
        key(window, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        assert editor.doc == original
        key(window, Qt.Key.Key_Y, Qt.KeyboardModifier.ControlModifier)
        assert set(editor.parts_by_ref) == {'R21', 'R22', 'C21'}

        click_item(window, 'syncButton')
        click_item(window, 'syncApply')
        assert editor.view == 'pcb' and {item['ref'] for item in editor.doc['pcb']['placements']} == set(editor.parts_by_ref)
        designators(window)
        click_item(window, 'designatorScope-bottom')
        click_item(window, 'designatorAction-clear')
        preview_count(window, '2 / 2')
        capture(window, output, 'pcb-preview.png')
        click_item(window, 'designatorConfirm')
        assert references.display(editor.item('placement', 'R22')) == 'R?'
        assert references.display(editor.item('placement', 'R21')) == 'R21'
        key(window, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
        saved, _ = storage.load(target)
        assert saved == editor.doc
        click_item(window, 'menu-文件')
        pick_menu_text(window, '重新载入磁盘版')
        click_item(window, 'pcbTab')
        assert references.display(editor.item('placement', 'C21')) == 'C?'
        click_item(window, 'menu-设计')
        click_item(window, 'syncReverseMenu')
        click_item(window, 'syncApply')
        click_item(window, 'bomButton')
        assert not find_item(window, 'bomConfirm').isEnabled()
        click_item(window, 'bomCancel')

        click_item(window, 'pcbTab')
        designators(window)
        click_item(window, 'designatorScope-bottom')
        type_text(window, 'designatorStart', '31')
        preview_count(window, '2 / 2')
        click_item(window, 'designatorConfirm')
        click_world(window, canvas, (43, 36))
        assert editor.selected == ('placement', 'R31')
        type_text(window, 'property-ref', 'R35', True)
        assert 'R35' not in editor.parts_by_ref and editor.selected == ('placement', 'R35')
        click_item(window, 'menu-设计')
        click_item(window, 'syncReverseMenu')
        click_item(window, 'syncApply')
        assert 'R35' in editor.parts_by_ref
        click_item(window, 'menu-导出')
        click_item(window, 'exportBomMenu')
        click_item(window, 'bomGrouped')
        assert find_item(window, 'bomPreviewRows').property('count') == 2
        capture(window, output, 'grouped-bom.png')
        file_dialog = window.findChild(QObject, 'exportDialog')
        file_dialog.setProperty('currentFolder', QUrl.fromLocalFile(str(directory)))
        click_item(window, 'bomConfirm')
        assert file_dialog.property('visible')
        chooser = next((candidate for candidate in app.topLevelWindows() if isinstance(candidate, QQuickWindow)
                        and candidate.isVisible() and candidate.title() == '导出 BOM CSV'), window)
        type_text(chooser, 'fileNameTextField', 'grouped.csv', True)
        assert QTest.qWaitForWindowActive(window, 3000), 'BOM 导出关闭后应返回主窗口'
        QTest.qWait(250)
        with (directory / 'grouped.csv').open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream))
        assert {row['References']: row['Quantity'] for row in rows} == {'C31': '1', 'R21, R35': '2'}
        assert not editor.erc and not editor.drc
        key(window, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
        assert storage.load(target)[0] == editor.doc
        window.close()
        app.processEvents()
    print('GUI: both designator dialogs, numbering preview, shared BOM groups, saved pending refs and CSV passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/annotation-check'))
