from pathlib import Path
import tempfile

from PySide6.QtCore import QPointF, Qt
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import project, storage
from gencircuit.app import create_application, create_window
from gencircuit.demo import led_demo
from tests.gui_pours import capture, click_item, click_world, find_item, key
from tests.gui_window_arrangement import drag, open_library, reference_click, tab_menu
from tests.gui_workspace import exists, ordered_row


CONTROL = Qt.KeyboardModifier.ControlModifier
SHIFT = Qt.KeyboardModifier.ShiftModifier


def world_position(canvas, at):
    point = QPointF(*canvas.screen(at))
    assert 0 <= point.x() < canvas.width() and 0 <= point.y() < canvas.height(), (at, point, canvas.width(), canvas.height())
    return canvas.mapToScene(point).toPoint()


def click_at(window, canvas, at, modifiers=Qt.KeyboardModifier.NoModifier, button=Qt.MouseButton.LeftButton):
    QTest.mouseClick(window, button, modifiers, world_position(canvas, at), 30)
    QTest.qWait(100)


def move_at(window, canvas, at):
    QTest.mouseMove(window, world_position(canvas, at), 25)
    QTest.qWait(100)


def launch(path):
    engine, editor = create_window(path)
    window = engine.rootObjects()[0]
    assert QTest.qWaitForWindowExposed(window, 4000)
    window.resize(1450, 880)
    QTest.qWait(150)
    assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
    return engine, window, editor


def transfer_flow(app, target, output):
    source = project.apply(led_demo(), [
        {'op': 'designator.rename', 'view': 'schematic', 'ref': 'R1', 'new_ref': 'R7'},
        {'op': 'designator.rename', 'view': 'pcb', 'ref': 'R1', 'new_ref': 'R8'},
        {'op': 'pcb.place', 'ref': 'R8', 'side': 'bottom', 'rotation': 90},
        {'op': 'keepout.add', 'id': 'NoBottom', 'shape': {'type': 'rect', 'bounds': [23.25, 9.25, 25, 11]},
         'blocks': ['placement'], 'layers': ['B.Cu']},
        {'op': 'part.add', 'ref': 'TP99', 'symbol': 'testpoint', 'at': [180, 110]},
    ])
    original, _ = storage.save(target, source)
    engine, window, editor = launch(target)

    def select_pair():
        if editor.view == 'pcb':
            click_item(window, 'schematicTab')
        canvas = find_item(window, 'designCanvas')
        click_at(window, canvas, editor.parts_by_ref['J1']['at'])
        click_at(window, canvas, editor.parts_by_ref['R7']['at'], SHIFT)
        assert editor.selection == (('part', 'J1'), ('part', 'R7')), editor.selection
        return canvas

    canvas = select_pair()
    click_item(window, 'menu-设计')
    assert find_item(window, 'crossProbeMenu').y() < find_item(window, 'transferLayoutMenu').y()
    capture(window, output, 'design-menu.png')
    click_item(window, 'transferLayoutMenu')
    assert editor.tool == 'transfer' and editor.selection == (('placement', 'J1'), ('placement', 'R8'))
    canvas = find_item(window, 'designCanvas')
    move_at(window, canvas, (10, 10))
    assert 'NoBottom' in canvas.transferInfo['error'], canvas.transferInfo
    assert find_item(window, 'layoutTransferBanner').property('blocked')
    click_at(window, canvas, (10, 10))
    assert editor.tool == 'transfer' and editor.doc == original and not editor.canUndo
    key(window, Qt.Key.Key_Escape)
    assert editor.tool == 'select' and editor.doc == original and not exists(window, 'layoutTransferBanner')

    canvas = select_pair()
    click_at(window, canvas, editor.parts_by_ref['R7']['at'], button=Qt.MouseButton.RightButton)
    click_item(window, 'objectTransferLayoutMenu')
    assert editor.tool == 'transfer'
    click_at(window, canvas, (10, 20), button=Qt.MouseButton.RightButton)
    assert editor.tool == 'select' and editor.doc == original

    tab_menu(window, 'pcbTab')
    click_item(window, 'splitVertical')
    reference_click(window, 'sheet:P1', editor.parts_by_ref['J1']['at'])
    canvas = select_pair()
    click_at(window, canvas, editor.parts_by_ref['TP99']['at'])
    key(window, Qt.Key.Key_X, CONTROL | SHIFT)
    assert editor.view == 'schematic' and editor.statusError and 'TP99' in editor.statusText
    canvas = select_pair()
    key(window, Qt.Key.Key_X, CONTROL | SHIFT)
    assert editor.activeDesignDocument == 'pcb' and editor.tool == 'transfer' and window.property('splitMode')
    assert exists(window, 'referenceCanvas-sheet:P1')
    move_at(window, canvas, (10, 20))
    moved = canvas.snapshot['paste_preview'][0]['objects']['placement']
    assert {(item['ref'], tuple(item['at']), item['side']) for item in moved} == {('J1', (10, 25), 'top'), ('R8', (24, 20), 'bottom')}
    assert canvas.transferInfo == {'count': 2, 'error': ''} and editor.doc == original
    capture(window, output, 'layout-transfer.png')
    click_at(window, canvas, (10, 20))
    assert editor.tool == 'select' and editor.item('placement', 'R8')['rotation'] == 90
    assert editor.item('placement', 'J1')['at'] == [10, 25] and editor.item('placement', 'R8')['at'] == [24, 20]
    assert editor.doc['pcb']['tracks'] == original['pcb']['tracks'] and editor.doc['pcb']['nets'] == original['pcb']['nets']
    changed = editor.doc
    key(window, Qt.Key.Key_Z, CONTROL)
    assert editor.doc == original and not editor.canUndo
    key(window, Qt.Key.Key_Y, CONTROL)
    assert editor.doc == changed
    key(window, Qt.Key.Key_S, CONTROL)
    assert storage.load(target)[0] == editor.doc and not editor.dirty
    window.close()
    app.processEvents()


def clipboard_flow(app, target, output):
    source = project.apply(project.blank('工作区复制演示'), [
        {'op': 'library.symbol.add', 'id': 'Vector', 'name': '图形库'},
        {'op': 'library.footprint.add', 'id': 'Ink', 'name': '丝印库'},
        {'op': 'graphic.add', 'type': 'rect', 'points': [[0, 0], [40, 30]], 'fill': '#dce9fc', 'color': '#205ab2', 'style': 'dash'},
        {'op': 'graphic.add', 'type': 'arc', 'points': [[70, 30], [110, 30], [90, 10]], 'color': '#416da8'},
        {'op': 'silkline.add', 'points': [[5, 6], [10, 6], [10, 9]], 'width': 0.24},
        {'op': 'silkshape.add', 'shape': {'type': 'circle', 'center': [16, 9], 'radius': 2}, 'width': 0.27},
    ])
    original, _ = storage.save(target, source)
    engine, window, editor = launch(target)
    design = find_item(window, 'designCanvas')
    lib = editor.library_editor
    open_library(window, 'symbol', 'Vector')
    if window.property('bottomPage'):
        key(window, Qt.Key.Key_S)
    tab_menu(window, 'libraryTab-symbol-Vector')
    click_item(window, 'splitVertical')
    assert window.property('splitMode') and editor.documentLayout.active == 'symbol:Vector'
    reference_click(window, 'sheet:P1', (20, 0))
    assert editor.selected == ('graphic', 'Graphic1')
    click_at(window, design, (90, 10), SHIFT)
    assert set(editor.selection) == {('graphic', 'Graphic1'), ('graphic', 'Graphic2')}
    key(window, Qt.Key.Key_C, CONTROL)
    click_item(window, 'libraryTab-symbol-Vector')
    drawing = find_item(window, 'libraryCanvas')
    key(window, Qt.Key.Key_V, CONTROL)
    assert lib.tool == 'paste' and editor.doc == original
    move_at(window, drawing, (-70, -40))
    assert drawing.snapshot['cursor'] == (-70, -40) and len(drawing.snapshot['graphics']) == 2
    capture(window, output, 'symbol-paste.png')
    key(window, Qt.Key.Key_Escape)
    assert lib.tool == 'select' and not lib.entry()['graphics']
    click_item(window, 'menu-编辑')
    click_item(window, 'pasteObjectsMenu')
    click_world(window, drawing, (-70, -40))
    assert lib.selection == (('graphics', 'G1'), ('graphics', 'G2'))
    graphics = lib.entry()['graphics']
    assert graphics[0]['start'] == [-70, -40] and graphics[0]['fill'] == '#dce9fc' and graphics[0]['style'] == 'dash'
    assert graphics[1]['type'] == 'arc' and graphics[1]['points'] == [[0, -10], [40, -10], [20, -30]]
    key(window, Qt.Key.Key_F)
    drag(window, world_position(drawing, (-76, -46)), world_position(drawing, (48, -2)))
    assert len(lib.selection) == 2
    click_at(window, drawing, (20, -30), button=Qt.MouseButton.RightButton)
    click_item(window, 'libraryCopyMenu')
    click_item(window, 'schematicTab')
    key(window, Qt.Key.Key_V, CONTROL)
    assert editor.tool == 'paste'
    click_world(window, design, (0, 70))
    shapes = editor.get_sheet()['graphics']
    assert shapes[2]['points'] == [[0, 70], [40, 100]] and shapes[2]['fill'] == '#dce9fc'
    assert shapes[3]['points'] == [[70, 100], [110, 100], [90, 80]] and shapes[3]['type'] == 'arc'
    key(window, Qt.Key.Key_Z, CONTROL)
    assert len(editor.get_sheet()['graphics']) == 2
    key(window, Qt.Key.Key_Z, CONTROL)
    assert editor.doc == original

    open_library(window, 'footprint', 'Ink')
    if window.property('bottomPage'):
        key(window, Qt.Key.Key_S)
    click_item(window, 'pcbTab')
    click_at(window, design, (7, 6))
    click_at(window, design, (18, 9), SHIFT)
    assert set(editor.selection) == {('silkline', 'SL1'), ('silkshape', 'SS1')}
    key(window, Qt.Key.Key_C, CONTROL)
    click_item(window, 'libraryTab-footprint-Ink')
    drawing = find_item(window, 'libraryCanvas')
    key(window, Qt.Key.Key_V, CONTROL)
    click_world(window, drawing, (-6, -4))
    graphics = lib.entry()['graphics']
    assert graphics[0]['points'] == [[-6, -4], [-1, -4], [-1, -1]] and graphics[0]['width'] == 0.24
    assert graphics[1]['center'] == [5, -1] and graphics[1]['radius'] == 2
    key(window, Qt.Key.Key_C, CONTROL)
    click_item(window, 'pcbTab')
    editor.setLayer('B.SilkS')
    key(window, Qt.Key.Key_V, CONTROL)
    move_at(window, design, (20, 20))
    assert editor.tool == 'paste' and editor.paste_data[0]['objects']['silkshape'][0]['layer'] == 'B.SilkS'
    capture(window, output, 'pcb-silk-paste.png')
    click_world(window, design, (20, 20))
    line = editor.doc['pcb']['silk_lines'][-1]
    circle = editor.doc['pcb']['silk_shapes'][-1]
    assert (line['points'], line['layer']) == ([[20, 20], [25, 20], [25, 23]], 'B.SilkS')
    assert (circle['shape']['center'], circle['shape']['radius'], circle['layer']) == ([31, 23], 2, 'B.SilkS')
    key(window, Qt.Key.Key_S, CONTROL)
    reopened, _ = storage.load(target)
    assert reopened == editor.doc and len(reopened['library']['footprint'][0]['graphics']) == 2
    window.close()
    app.processEvents()


def run(output=None):
    app = create_application()
    with tempfile.TemporaryDirectory() as folder:
        transfer_flow(app, Path(folder) / 'layout-transfer.gcp', output)
        clipboard_flow(app, Path(folder) / 'library-clipboard.gcp', output)
    print('GUI: layout transfer menu, context menu, shortcut, keepout and undo; symbol and PCB silkscreen clipboard in split panes passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/layout-clipboard'))
