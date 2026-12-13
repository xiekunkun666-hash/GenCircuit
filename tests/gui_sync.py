import csv
from pathlib import Path
import tempfile

from PySide6.QtCore import QCoreApplication, QMetaObject, QObject, Qt, QUrl, qInstallMessageHandler
from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import project, references, storage
from gencircuit.app import create_application, create_window
from tests.gui_library import choose, type_text
from tests.gui_pours import capture, click_item, find_item, key
from tests.gui_workspace import frame
from tests.test_assembly import sample_project


CTRL = Qt.KeyboardModifier.ControlModifier


def menu(window, forward_text, reverse_text):
    click_item(window, 'menu-设计')
    forward, reverse = 'syncForwardMenu', 'syncReverseMenu'
    assert find_item(window, forward).property('text') == forward_text
    assert find_item(window, reverse).property('text') == reverse_text
    assert frame(window, forward)[1] < frame(window, reverse)[1] < frame(window, 'designatorMenu')[1]


def run(output=None):
    notes = []
    qInstallMessageHandler(lambda mode, context, message: notes.append(message))
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    app = create_application()
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        target = folder / 'exchange.gcp'
        original = sample_project()
        staged = project.apply(original, [
            {'op': 'label.update', 'id': 'L1', 'name': 'PGND'}, {'op': 'label.update', 'id': 'L2', 'name': 'PGND'},
            {'op': 'part.update', 'ref': 'R1', 'value': '10k'},
            {'op': 'part.add', 'symbol': 'testpoint', 'ref': 'TP9', 'at': [110, 100]},
            {'op': 'label.add', 'name': 'SPARE', 'anchor': {'pin': ['TP9', '1']}},
            {'op': 'library.device.add', 'id': 'AlternateSmd', 'name': '替代贴片件', 'symbol': 'AsymmetricSymbol',
             'footprint': 'AsymPad', 'value': 'ALT'},
        ])
        staged, _ = storage.save(target, staged)
        engine, editor = create_window(target)
        window = engine.rootObjects()[0]
        assert QTest.qWaitForWindowExposed(window, 4000), notes
        assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
        window.resize(1000, 660)
        QTest.qWait(160)

        menu(window, '更新/转换原理图到PCB', '从PCB导入变更')
        click_item(window, 'syncForwardMenu')
        assert find_item(window, 'syncCount').property('text').startswith('5 / 5')
        assert find_item(window, 'syncUpdateTracks').property('checked')
        capture(window, output, 'forward-compact.png')
        click_item(window, 'syncCancel')
        assert editor.doc == staged and editor.view == 'schematic'

        key(window, Qt.Key.Key_I, Qt.KeyboardModifier.AltModifier)
        click_item(window, 'syncGroupSubject')
        click_item(window, 'syncSort-after')
        type_text(window, 'syncFilter', 'TP9')
        assert find_item(window, 'syncRows').property('count') == 3
        click_item(window, 'syncGroupCheck-TP9')
        assert find_item(window, 'syncCount').property('text').startswith('3 / 5')
        click_item(window, 'syncUpdateTracks')
        click_item(window, 'syncApply')
        assert editor.view == 'pcb' and editor.item('placement', 'TP9') is None
        assert editor.doc['pcb']['tracks'] == original['pcb']['tracks']
        assert editor.item('placement', 'R1')['value'] == '10k' and editor.doc['pcb']['nets'][0]['name'] == 'PGND'
        key(window, Qt.Key.Key_Z, CTRL)
        assert editor.doc == staged

        menu(window, '从原理图导入变更', '更新PCB到原理图')
        click_item(window, 'syncForwardMenu')
        click_item(window, 'syncApply')
        assert editor.item('placement', 'TP9') and editor.doc['pcb']['tracks'][0]['net'] == 'PGND'
        assert editor.doc['pcb']['tracks'][0]['points'] == original['pcb']['tracks'][0]['points']

        window.resize(1240, 790)
        QTest.qWait(140)
        click_item(window, 'nav-tab-2')
        click_item(window, 'nav-item-R2')
        uid = editor.item('placement', 'R2')[references.UID]
        type_text(window, 'property-ref', 'R55', True)
        choices = next(field['choices'] for field in editor.fields if field['key'] == 'symbol')
        choose(window, 'choice-symbol', choices.index('AlternateSmd'))
        assert editor.item('placement', 'R55')['symbol'] == 'AlternateSmd'
        assert editor.item('part', 'R2')['value'] == 'ASYM-2'
        click_item(window, 'crossProbe')
        assert editor.selected == ('part', 'R2')
        click_item(window, 'crossProbe')
        assert editor.selected == ('placement', 'R55')

        menu(window, '从原理图导入变更', '更新PCB到原理图')
        click_item(window, 'syncReverseMenu')
        assert find_item(window, 'syncCount').property('text').startswith('3 / 3')
        assert editor.commit([{'op': 'project.rename', 'name': '预览已改变'}])
        QTest.qWait(100)
        assert not find_item(window, 'syncApply').isEnabled()
        click_item(window, 'syncRefresh')
        capture(window, output, 'reverse-confirm.png')
        click_item(window, f'syncCheck-value/{uid}')
        assert find_item(window, 'syncCount').property('text').startswith('2 / 3')

        chooser = window.findChild(QObject, 'syncReportFileDialog')
        chooser.setProperty('currentFolder', QUrl.fromLocalFile(str(folder)))
        click_item(window, 'syncExport')
        assert chooser.property('visible')
        file_window = next((candidate for candidate in app.topLevelWindows() if isinstance(candidate, QQuickWindow)
                            and candidate.isVisible() and candidate.title() == '导出变更报告'), window)
        try:
            type_text(file_window, 'fileNameTextField', 'changes.csv')
            entry = find_item(file_window, 'fileNameTextField')
            assert entry.property('text') == 'changes.csv', entry.property('text')
            entry.forceActiveFocus()
            key(file_window, Qt.Key.Key_Return)
            for _ in range(25):
                if not chooser.property('visible') and (folder / 'changes.csv').is_file():
                    break
                QTest.qWait(100)
            assert not chooser.property('visible'), (chooser.property('selectedFile'), notes)
        finally:
            if chooser.property('visible'):
                QMetaObject.invokeMethod(chooser, 'close')
        window.requestActivate()
        assert QTest.qWaitForWindowActive(window, 3000), notes
        dialog = window.findChild(QObject, 'syncDialog')
        assert (folder / 'changes.csv').is_file(), (chooser.property('selectedFile'), editor.notice, dialog.property('failure'), notes)
        with (folder / 'changes.csv').open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream))
        assert {row['属性']: row['勾选'] for row in rows} == {'位号': '是', '器件 / 封装': '是', '数值 / 型号': '否'}

        board_before = editor.doc['pcb']
        click_item(window, 'syncApply')
        assert editor.view == 'schematic' and editor.item('part', 'R55')['symbol'] == 'AlternateSmd'
        assert editor.item('part', 'R55')['value'] == 'ASYM-2' and editor.doc['pcb'] == board_before
        assert editor.get_sheet()['labels'][1]['anchor'] == {'pin': ['R55', '1']}
        assert QTest.qWaitForWindowActive(window, 3000)
        QTest.qWait(160)
        key(window, Qt.Key.Key_Z, CTRL)
        assert editor.item('part', 'R2') is not None and editor.doc['pcb'] == board_before, (
            window.activeFocusItem(), editor.notice, len(editor.undo_stack), dialog.property('visible'), notes)
        key(window, Qt.Key.Key_Y, CTRL)
        assert editor.item('part', 'R55') is not None
        menu(window, '更新/转换原理图到PCB', '从PCB导入变更')
        click_item(window, 'syncReverseMenu')
        click_item(window, 'syncApply')
        assert editor.item('part', 'R55')['value'] == 'ALT' and not editor.drc
        key(window, Qt.Key.Key_S, CTRL)
        saved, _ = storage.load(target)
        assert saved == editor.doc
        assert editor.openProject(QUrl.fromLocalFile(str(target)))
        assert editor.item('part', 'R55')[references.UID] == uid

        missing = editor.item('part', 'C1')[references.UID]
        assert editor.commit([{'op': 'pcb.remove', 'ref': 'C1'}])
        menu(window, '更新/转换原理图到PCB', '从PCB导入变更')
        click_item(window, 'syncReverseMenu')
        assert '1 项提示' in find_item(window, 'syncCount').property('text')
        assert not find_item(window, f'syncCheck-remove/{missing}').isEnabled()
        capture(window, output, 'reverse-warning.png')
        click_item(window, f'syncLocate-remove/{missing}')
        assert editor.selected == ('part', 'C1')
        editor.select(None)
        click_item(window, 'syncLog-C1')
        assert editor.selected == ('part', 'C1')
        window.close()
        app.processEvents()
        bad = [note for note in notes if any(word in note for word in ('TypeError', 'ReferenceError', 'Binding loop', 'Unable to assign'))]
        assert not bad, bad
    qInstallMessageHandler(None)
    print('GUI: both sync menus, Alt+I, filtering, partial import, PCB-only properties, report export, stale preview, undo, reopen and log location passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/board-sync'))
