import csv
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile

from PySide6.QtCore import QCoreApplication, QObject, QPointF, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest

from gencircuit import project, storage, testpoints
from gencircuit.app import create_application
from tests.gui_layout_clipboard import click_at, launch, move_at
from tests.gui_library import choose, drag, pick_menu_text, type_text
from tests.gui_pours import capture, click, click_item, find_item, key
from tests.gui_window_arrangement import center
from tests.gui_workspace import exists
from tests.test_testpoints import EXAMPLE


KEY = Qt.Key
CONTROL = Qt.KeyboardModifier.ControlModifier


def probe_menu(window, entry):
    click_item(window, 'menu-放置')
    pick_menu_text(window, '测试点')
    assert center(window, 'placeTestpointSingle').y() < center(window, 'placeTestpointAuto').y()
    click_item(window, 'placeTestpoint' + entry)


def widget_with_text(window, text, control):
    items = [window.contentItem()]
    while items:
        item = items.pop()
        if item.isVisible() and item.inherits(control) and item.property('text') == text:
            return item
        items.extend(item.childItems())
    raise AssertionError(text)


def save_report(window, directory, name, suffix, output, *, existing=False, browse=False):
    click_item(window, 'menu-导出')
    assert center(window, 'cplMenuItem').y() < center(window, 'exportTestpointsMenu').y()
    click_item(window, 'exportTestpointsMenu')
    name_field = find_item(window, 'testpointReportName')
    assert name_field.property('text').startswith('TestPoint_ProbeLab_')
    type_text(window, 'testpointReportName', name)
    click_item(window, 'testpointReport' + suffix.title())
    dialog = window.findChild(QObject, 'testpointExportDialog')
    assert Path(dialog.property('folder').toLocalFile()) == directory
    if browse:
        directory = directory / 'reports'
        directory.mkdir()
        click_item(window, 'testpointReportBrowse')
        QTest.qWait(180)
        chooser = next((candidate for candidate in QGuiApplication.instance().topLevelWindows() if isinstance(candidate, QQuickWindow)
                        and candidate.isVisible() and candidate.title() == '选择报告文件夹'), window)
        entry = find_item(chooser, 'folderDialogDelegate0')
        assert Path(entry.property('fileUrl').toLocalFile()) == directory
        click_item(chooser, 'folderDialogDelegate0')
        accept = widget_with_text(chooser, '选择此文件夹', 'QQuickAbstractButton')
        click(chooser, accept.mapToScene(QPointF(accept.width() / 2, accept.height() / 2)).toPoint())
        assert Path(dialog.property('folder').toLocalFile()) == directory
    capture(window, output, 'report-dialog-' + suffix + '.png')
    target = directory / f'{name}.{suffix}'
    if existing:
        target.write_bytes(b'saved earlier')
        click_item(window, 'testpointReportChoose')
        assert dialog.property('visible') and target.read_bytes() == b'saved earlier'
        assert find_item(window, 'testpointReportChoose').property('text') == '覆盖'
    click_item(window, 'testpointReportChoose')
    assert not dialog.property('visible') and target.is_file(), (dialog.property('failure'), list(directory.iterdir()))
    return target


def run(output=None):
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    app = create_application()
    with tempfile.TemporaryDirectory() as folder:
        directory = Path(folder)
        target = directory / 'testpoints.gcp'
        source = project.apply(project.blank('ProbeLab'), [row for row in json.loads(EXAMPLE.read_bytes())['ops']
                                                           if not row['op'].startswith('testpoint.')])
        storage.save(target, source)
        engine, window, editor = launch(target)
        canvas = find_item(window, 'designCanvas')
        click_item(window, 'menu-放置')
        assert not exists(window, 'placeTestpointSingle')
        key(window, KEY.Key_Escape)
        click_item(window, 'pcbTab')
        click_item(window, 'menu-放置')
        line_menu, probe_entry = (widget_with_text(window, name, 'QQuickMenuItem') for name in ('线条', '测试点'))
        assert line_menu.mapToScene(QPointF()).y() < probe_entry.mapToScene(QPointF()).y() < center(window, 'placeSilkText').y()
        key(window, KEY.Key_Escape)
        click_item(window, 'menu-导出')
        click_item(window, 'exportTestpointsMenu')
        assert not find_item(window, 'testpointReportChoose').isEnabled()
        key(window, KEY.Key_Escape)

        probe_menu(window, 'Single')
        assert editor.tool == 'testpoint' and find_item(window, 'choice-pad-side')
        move_at(window, canvas, (8, 12))
        assert canvas.snapshot['pad_ghost']['testpoint'] and canvas.snapshot['pad_ghost']['number'] == 'TP1'
        click_at(window, canvas, (8, 12))
        key(window, KEY.Key_Escape)
        click_at(window, canvas, (8, 12))
        assert editor.selectionTitle == '测试点 · TP1' and editor.item('pad', 'TPad1')['net'] == 'DATA'
        choose(window, 'choice-pad-side', 1)
        assert editor.item('pad', 'TPad1')['side'] == 'B.Cu', editor.statusText
        choose(window, 'choice-pad-side', 2)
        type_text(window, 'property-pad-drill', '0.25', True)
        assert editor.item('pad', 'TPad1')['drill'] == 0.25
        choose(window, 'choice-pad-side', 0)
        assert editor.item('pad', 'TPad1')['drill'] == 0 and editor.item('pad', 'TPad1')['side'] == 'F.Cu'
        choose(window, 'choice-pad-shape', 1)
        type_text(window, 'property-pad-size-x', '1.2', True)
        type_text(window, 'property-pad-size-y', '0.9', True)
        type_text(window, 'property-pad-corner', '25', True)
        key(window, KEY.Key_R)
        assert (editor.item('pad', 'TPad1')['shape'], editor.item('pad', 'TPad1')['rotation']) == ('rect', 90)
        choose(window, 'choice-pad-locked', 1)
        assert editor.item('pad', 'TPad1')['locked'] and not editor.canRemove and not editor.canFlip
        assert find_item(window, 'property-pad-x').property('readOnly')
        drag(window, canvas, (8, 12), (11, 12))
        key(window, KEY.Key_Delete)
        assert editor.item('pad', 'TPad1')['at'] == [8, 12]
        choose(window, 'choice-pad-locked', 0)
        assert editor.canRemove and 'locked' not in editor.item('pad', 'TPad1')
        capture(window, output, 'manual-property.png')

        probe_menu(window, 'Auto')
        autogen = window.findChild(QObject, 'testpointAutoDialog')
        assert autogen.property('visible')
        click_item(window, 'testpointSelectAll')
        assert not find_item(window, 'testpointGenerate').isEnabled()
        type_text(window, 'testpointFilter', 'RETURN')
        assert not exists(window, 'testpointNet-DATA')
        click_item(window, 'testpointNet-RETURN')
        type_text(window, 'testpointQuantity-RETURN', '2')
        batch_size = find_item(window, 'testpointBatchCount')
        batch_size.setProperty('value', 3)
        click_item(window, 'testpointSetCount')
        assert find_item(window, 'testpointQuantity-RETURN').property('text') == '3'
        type_text(window, 'testpointQuantity-RETURN', '2')
        click_item(window, 'testpointBottom')
        type_text(window, 'testpointPrefix', 'BOT')
        type_text(window, 'testpointSizeX', '0.81')
        capture(window, output, 'automatic-dialog.png')
        click_item(window, 'testpointGenerate')
        assert not autogen.property('visible'), autogen.property('failure')
        assert window.property('bottomPage') == 'log' and editor.testpointCount == 3 and not editor.drc, editor.log
        probe = testpoints.entries(editor.doc['pcb'])[1]
        assert (probe['number'], probe['net'], probe['side'], probe['size']) == ('BOT1', 'RETURN', 'B.Cu', [0.81, 0.81])
        click_item(window, 'testpointLog-' + probe['id'])
        assert editor.selected == ('pad', probe['id']) and editor.selectionTitle == '测试点 · BOT1'
        assert abs(canvas.screen(probe['at'])[0] - canvas.width() / 2) < 2
        capture(window, output, 'log-position.png')
        key(window, KEY.Key_Z, CONTROL)
        assert editor.testpointCount == 1
        key(window, KEY.Key_Y, CONTROL)
        assert editor.testpointCount == 3

        window.resize(1000, 660)
        QTest.qWait(160)
        probe_menu(window, 'Auto')
        click_item(window, 'testpointSelectAll')
        type_text(window, 'testpointFilter', 'PWR')
        click_item(window, 'testpointNet-PWR')
        click_item(window, 'testpointTop')
        click_item(window, 'testpointMultiLayer')
        type_text(window, 'testpointPrefix', 'PWR')
        type_text(window, 'testpointSizeX', '1.2')
        type_text(window, 'testpointDrill', '0.4')
        capture(window, output, 'automatic-compact.png')
        click_item(window, 'testpointGenerate')
        assert not autogen.property('visible'), autogen.property('failure')
        through = testpoints.entries(editor.doc['pcb'])[-1]
        assert (through['number'], through['drill'], through['net']) == ('PWR1', 0.4, 'PWR') and not editor.drc

        probe_menu(window, 'Auto')
        click_item(window, 'testpointRemoveMode')
        click_item(window, 'testpointBottom')
        click_item(window, 'testpointSelectAll')
        type_text(window, 'testpointFilter', 'RETURN')
        click_item(window, 'testpointNet-RETURN')
        click_item(window, 'testpointGenerate')
        assert not autogen.property('visible'), autogen.property('failure')
        assert editor.testpointCount == 2 and any('移除 BOT1' in row['message'] for row in editor.log)
        key(window, KEY.Key_Z, CONTROL)
        assert editor.testpointCount == 4

        csv_out = save_report(window, directory, 'bench-fixture', 'csv', output, existing=True)
        with csv_out.open(newline='', encoding='utf-8-sig') as stream:
            rows = list(csv.DictReader(stream))
        assert [row['Number'] for row in rows] == ['BOT1', 'BOT2', 'PWR1', 'TP1']
        assert rows[2]['Layer'] == 'Multi-Layer' and rows[-1]['Center X'] == '6 mm'
        xlsx_out = save_report(window, directory, 'probe-grid', 'xlsx', output, browse=True)
        with ZipFile(xlsx_out) as archive:
            assert b'Multi-Layer' in archive.read('xl/worksheets/sheet1.xml')
        assert QTest.qWaitForWindowActive(window, 1800) and window.property('canvasFocused')
        key(window, KEY.Key_S, CONTROL)
        saved, _ = storage.load(target)
        assert saved == editor.doc and not editor.dirty, editor.statusText
        click_item(window, 'menu-文件')
        pick_menu_text(window, '重新载入磁盘版')
        click_item(window, 'pcbTab')
        assert editor.doc == saved and editor.testpointCount == 4
        window.close()
        app.processEvents()
        QTest.qWait(100)
    print('GUI: PCB test point menus, manual properties, filtered generation, log navigation, both faces and through pads, undo, CSV/XLSX dialogs, and reload passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/testpoints-ui'))
