from pathlib import Path
import sys
import tempfile

from PySide6.QtCore import QMimeData, QPoint, QPointF, QSettings, QUrl, Qt, qInstallMessageHandler
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import fragments, project, schematic, schematic_table as tables, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from tests.gui_library import pick_menu_text, type_text
from tests.gui_pours import capture, click_item, click_world, find_item, key
from tests.gui_schematic_editing import at_pixel, cursor, drag
from tests.gui_sheets import right_click
from tests.gui_workspace import exists, frame, ordered_row


KEY = Qt.Key
CONTROL = Qt.KeyboardModifier.ControlModifier
SHIFT = Qt.KeyboardModifier.ShiftModifier


def design():
    return project.apply(project.blank('接口控制板'), [
        {'op': 'part.add', 'symbol': 'testpoint', 'at': [-170, -92]},
        {'op': 'part.add', 'symbol': 'testpoint', 'at': [-40, -92]},
        {'op': 'wire.add', 'points': [{'pin': ['TP1', '1']}, {'pin': ['TP2', '1']}]},
        {'op': 'label.add', 'name': 'INPUT', 'anchor': {'pin': ['TP1', '1']}},
        {'op': 'text.add', 'text': '接口定义与信号方向', 'at': [-170, -54]},
        {'op': 'text.add', 'text': 'Revision B · GenCircuit', 'at': [15, 161]},
        {'op': 'sheet.add', 'id': 'Notes', 'name': '说明页'},
    ])


def cell_at(item, row, column):
    grid = tables.Grid(item)
    left, top, right, bottom = grid.area(grid.span((row, column)))
    return (left + right) / 2, (top + bottom) / 2


def write_cell(window, text):
    assert find_item(window, 'tableCellTextEditor').hasActiveFocus()
    type_text(window, 'tableCellTextEditor', text)
    key(window, KEY.Key_Return)


def reframe(window, name, offset):
    grip = find_item(window, name)
    first = grip.mapToScene(QPointF(82, grip.height() / 2)).toPoint()
    last = first + QPoint(*offset)
    QTest.mousePress(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, first, 30)
    QTest.mouseMove(window, last, 50)
    QTest.mouseRelease(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, last, 30)
    QTest.qWait(60)


def run(output=None):
    messages = []
    handler = qInstallMessageHandler(lambda mode, context, message: messages.append(message))
    app = create_application()
    clipboard = app.clipboard()
    original_mime = QMimeData()
    if content := clipboard.mimeData():
        for name in content.formats():
            original_mime.setData(name, content.data(name))
    try:
        with tempfile.TemporaryDirectory() as folder:
            verify(app, Path(folder), output, messages)
    finally:
        if clipboard.ownsClipboard():
            clipboard.setMimeData(original_mime)
        qInstallMessageHandler(handler)
    print('GUI: OpenGL schematic table menus, both placement modes, formatting, mouse gestures, cell clipboard, shortcuts, undo, reopening and PDF passed.', flush=True)


def verify(app, directory, output, messages):
    target = directory / 'table-demo.gcp'
    original, _ = storage.save(target, design())
    settings = QSettings(str(directory / 'layout.ini'), QSettings.Format.IniFormat)
    engine, editor = create_window(target, settings=settings)
    assert engine.rootObjects(), messages
    window = engine.rootObjects()[0]
    canvas = window.findChild(DesignCanvas, 'designCanvas')
    tool = canvas.tableTool
    clipboard = app.clipboard()
    assert QTest.qWaitForWindowExposed(window, 4000)
    window.resize(1280, 750)
    QTest.qWait(180)
    assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
    ordered_row(window, ['tool-text', 'tool-graphic-image', 'tool-table', 'syncButton'])
    click_item(window, 'menu-放置')
    assert frame(window, 'placeImageMenu')[1] < frame(window, 'placeTableMenu')[1]
    click_item(window, 'placeTableMenu')
    assert find_item(window, 'createTableRows').property('text') == '3'
    assert find_item(window, 'createTableColumns').property('text') == '4'
    capture(window, output, '01-table-setup.png')
    type_text(window, 'createTableRows', '0')
    click_item(window, 'tablePlaceConfirm')
    assert exists(window, 'createTableRows') and editor.tool == 'select'
    type_text(window, 'createTableRows', '3')
    click_item(window, 'tablePlaceConfirm')
    assert editor.tool == 'table' and not editor.get_sheet()['tables'], (editor.tool, messages)
    first, last = (-170, -30), (150, 120)
    click_world(window, canvas, first)
    key(window, KEY.Key_Tab)
    assert exists(window, 'createTableColumns')
    click_item(window, 'tablePlaceConfirm')
    cursor(window, canvas, last)
    assert canvas.snapshot['table_origin'] == first, (canvas.snapshot['table_origin'], editor.statusText, messages)
    assert canvas.snapshot['table_ghost']['row_heights'] == [50] * 3
    capture(window, output, '02-two-corner-preview.png')
    click_world(window, canvas, last)
    assert editor.tool == 'table' and len(editor.get_sheet()['tables']) == 1
    key(window, KEY.Key_Escape)
    assert editor.tool == 'select'
    table = editor.item('table', 'Table1')
    assert tables.bounds(table) == (*first, *last)

    at = cell_at(table, 0, 0)
    click_world(window, canvas, at)
    QTest.mouseDClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at_pixel(canvas, at), 45)
    QTest.qWait(90)
    assert tool.cellMode and tool.cellEditor and canvas.snapshot['table_mask'], (tool.info, tool.cellEditor, messages)
    write_cell(window, '端子说明\n调试接口')
    assert tool.info['label'] == 'A2' and tool.info['text'] == ''
    key(window, KEY.Key_Up)
    assert tool.info['label'] == 'A1'
    type_text(window, 'tablePropertyStyle-fill', '#d8eaff', commit=True)
    assert tables.Grid(editor.item('table', 'Table1')).style((0, 0))['fill'] == '#d8eaff'
    canvas.forceActiveFocus()
    key(window, KEY.Key_Tab)
    assert tool.info['label'] == 'B1'
    key(window, KEY.Key_F2)
    write_cell(window, '说明')
    key(window, KEY.Key_Up)
    assert tool.info['label'] == 'B1'
    click_item(window, 'tableHorizontalOptions')
    pick_menu_text(window, '左对齐')
    assert tool.info['style']['horizontal'] == 'left'
    click_item(window, 'tableBorderOptions')
    pick_menu_text(window, '无边框')
    assert tool.info['style']['borders'] == [], (tool.info, messages)
    click_item(window, 'tableBorderOptions')
    pick_menu_text(window, '全边框')
    assert tool.info['style']['borders'] == list(tables.SIDES)
    key(window, KEY.Key_F2)
    type_text(window, 'tableCellTextEditor', '取消这次编辑')
    key(window, KEY.Key_Escape)
    assert tool.cellMode and tool.info['text'] == '说明'
    assert not exists(window, 'tableCellTextEditor')

    click_world(window, canvas, cell_at(table, 0, 0))
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, CONTROL, at_pixel(canvas, cell_at(table, 2, 3)), 30)
    assert tool.info['count'] == 2 and not tool.info['merge']
    click_world(window, canvas, cell_at(table, 0, 0))
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, SHIFT, at_pixel(canvas, cell_at(table, 1, 1)), 30)
    assert tool.info['count'] == 4 and tool.info['merge']
    ordered_row(window, ['table-above', 'table-below', 'table-left', 'table-right', 'table-deleteRows', 'table-deleteColumns'])
    shelf_before = frame(window, 'tableFloatingTools')
    reframe(window, 'tableToolsHeader', (-54, 13))
    assert frame(window, 'tableFloatingTools')[0] < shelf_before[0] - 30
    drag(window, canvas, cell_at(table, 0, 0), cell_at(table, 0, 1))
    assert tool.info['mergeWarn'] and tool.info['count'] == 2
    capture(window, output, '03-selection-and-tools.png')
    click_item(window, 'table-merge')
    click_item(window, 'tableMergeConfirm')
    table = editor.item('table', 'Table1')
    assert table['merges'] == [[0, 0, 0, 1]] and len(table['cells']) == 1
    assert tool.info['text'] == '端子说明\n调试接口'
    key(window, KEY.Key_Z, CONTROL)
    assert not editor.item('table', 'Table1')['merges']
    key(window, KEY.Key_Y, CONTROL)
    assert editor.item('table', 'Table1')['merges']
    click_item(window, 'table-split')
    table = editor.item('table', 'Table1')
    assert not table['merges'] and tool.info['count'] == 2
    click_item(window, 'table-below')
    assert tool.info['rows'] == 4
    click_item(window, 'table-deleteRows')
    assert tool.info['rows'] == 3
    click_world(window, canvas, cell_at(table, 1, 2))
    click_item(window, 'table-right')
    assert tool.info['columns'] == 5
    click_item(window, 'table-deleteColumns')
    assert tool.info['columns'] == 4

    click_world(window, canvas, cell_at(table, 0, 0))
    key(window, KEY.Key_C, CONTROL)
    assert clipboard.mimeData().hasFormat(tables.MIME)
    click_world(window, canvas, cell_at(table, 1, 1))
    key(window, KEY.Key_V, CONTROL)
    assert tool.info['style']['fill'] == '#d8eaff'
    right_click(window, at_pixel(canvas, cell_at(table, 2, 2)))
    click_item(window, 'pasteTableTextOnly')
    assert tool.info['text'] == '端子说明\n调试接口' and not tool.info['style']['fill']
    key(window, KEY.Key_Delete)
    assert not tool.info['text'] and editor.item('table', 'Table1')
    clipboard.setText('接线\t方向\r\n地线\t双向')
    click_world(window, canvas, cell_at(table, 1, 2))
    key(window, KEY.Key_V, CONTROL)
    table = editor.item('table', 'Table1')
    assert tables.Grid(table).records[2, 3]['text'] == '双向'

    key(window, KEY.Key_Escape)
    assert not tool.cellMode and editor.selected == ('table', 'Table1')
    drag(window, canvas, (-90, 0), (-70, 0), preview='table_drag')
    table = editor.item('table', 'Table1')
    assert table['column_widths'][:2] == [100, 60] and tables.bounds(table) == (*first, *last)
    drag(window, canvas, (150, 120), (170, 130), SHIFT, 'table_drag')
    table = editor.item('table', 'Table1')
    assert tables.bounds(table)[2] > 150 and len(set(round(new / old, 5) for new, old in zip(table['column_widths'], [100, 60, 80, 80]))) == 1
    drag(window, canvas, (-170, 30), (-150, 40), preview='table_drag')
    table = editor.item('table', 'Table1')
    assert table['at'] == [-150, -20]

    click_item(window, 'tool-table')
    click_item(window, 'tableMoreSettings')
    click_item(window, 'createTableMouseSize')
    type_text(window, 'createTableRows', '2')
    type_text(window, 'createTableColumns', '2')
    type_text(window, 'createTableHeight', '35')
    type_text(window, 'createTableWidth', '65')
    click_item(window, 'createTableStyle-bold')
    capture(window, output, '04-more-settings.png')
    click_item(window, 'tablePlaceConfirm')
    cursor(window, canvas, (-150, 145))
    assert canvas.snapshot['table_ghost']['column_widths'] == [65, 65]
    click_world(window, canvas, (-150, 150))
    key(window, KEY.Key_Escape)
    assert len(editor.get_sheet()['tables']) == 2
    assert editor.item('table', 'Table2')['style']['bold']
    click_item(window, 'zoomFit')
    header = cell_at(table, 0, 0)
    click_world(window, canvas, header)
    key(window, KEY.Key_Escape)
    key(window, KEY.Key_C, CONTROL)
    assert clipboard.mimeData().hasFormat(fragments.MIME)
    editor.setSheet('Notes')
    canvas.forceActiveFocus()
    key(window, KEY.Key_V, CONTROL)
    click_world(window, canvas, (-130, -70))
    assert len(editor.get_sheet()['tables']) == 1 and editor.item('table', 'Table1')['cells'] == table['cells']
    editor.setSheet('P1')
    canvas.forceActiveFocus()
    window.resize(1000, 660)
    QTest.qWait(170)
    ordered_row(window, ['tool-graphic-image', 'tool-table', 'syncButton', 'pdfButton'])
    click_item(window, 'zoomFit')
    capture(window, output, '05-narrow-schematic.png')
    assert schematic.analyze(editor.doc['schematic']) == schematic.analyze(original['schematic'])
    key(window, KEY.Key_S, CONTROL)
    saved, _ = storage.load(target)
    assert not editor.dirty and saved == editor.doc
    assert editor.openProject(QUrl.fromLocalFile(str(target))) and editor.doc == saved
    assert editor.item('table', 'Table1')['cells'] == table['cells']
    if output:
        copy_path = output / 'table-demo.gcp'
        if not copy_path.exists():
            storage.save(copy_path, saved)
    pdf = (output or directory) / 'table-demo.pdf'
    assert editor.exportProject('pdf', QUrl.fromLocalFile(str(pdf.resolve())))
    assert pdf.read_bytes().startswith(b'%PDF-')
    window.close()
    app.processEvents()
    warnings = [message for message in messages if any(marker in message for marker in ('Error:', 'Unable to assign', 'Binding loop', 'recursive rearrange'))]
    assert not warnings, warnings


if __name__ == '__main__':
    run(Path(sys.argv[1]) if len(sys.argv) > 1 else Path('.artifacts/schematic-table-ui'))
