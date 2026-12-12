from math import dist
from pathlib import Path
import tempfile

from PySide6.QtCore import QPointF, Qt
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from tests.gui_library import choose, pick_menu_text, type_text
from tests.gui_pours import capture, click, click_item, find_item, key
from tests.gui_workspace import exists, frame
from tests.test_jump import jump_board


def jump_key(window, target):
    key(window, Qt.Key.Key_J)
    click_item(window, 'quickJump' + target)


def is_centered(canvas, at, scale=None, marked=False):
    view = canvas.viewport()
    assert view[1:] == at and (scale is None or view[0] == scale), (view, at, scale)
    point = canvas.snapshot['jump_point']
    if marked:
        assert point is not None and dist(point, (canvas.width() / 2, canvas.height() / 2)) < 1e-6, point
    else:
        assert point is None, point


def counter(window, value):
    assert find_item(window, 'jumpCounter').property('text') == value


def run(output=None):
    app = create_application()
    with tempfile.TemporaryDirectory() as folder:
        location = Path(folder) / 'jump-demo.gcp'
        original, _ = storage.save(location, jump_board())
        before = location.read_bytes()
        engine, editor = create_window(location)
        window = engine.rootObjects()[0]
        canvas = window.findChild(DesignCanvas, 'designCanvas')
        assert QTest.qWaitForWindowExposed(window, 4000)
        assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
        QTest.qWait(150)

        initial_scale = canvas.viewport()[0]
        click_item(window, 'menu-编辑')
        pick_menu_text(window, '跳转（J）')
        assert all(exists(window, 'editJump' + item) for item in ('Origin', 'Point', 'Part', 'Net'))
        capture(window, output, 'schematic-jump-menu.png')
        click_item(window, 'editJumpOrigin')
        is_centered(canvas, (0, 0), initial_scale)

        jump_key(window, 'Point')
        assert find_item(window, 'jumpCoordinateX').hasActiveFocus()
        type_text(window, 'jumpCoordinateX', '(100+50)/2')
        key(window, Qt.Key.Key_Tab)
        assert find_item(window, 'jumpCoordinateY').hasActiveFocus()
        assert find_item(window, 'jumpCoordinateX').property('text') == '75'
        type_text(window, 'jumpCoordinateY', '1/0', True)
        assert exists(window, 'jumpCoordinateY') and find_item(window, 'jumpCoordinateY').property('text') == '0'
        assert '四则运算' in find_item(window, 'jumpCoordinateMessage').property('text')
        is_centered(canvas, (0, 0), initial_scale)
        type_text(window, 'jumpCoordinateY', '-15*2')
        capture(window, output, 'schematic-coordinate.png')
        key(window, Qt.Key.Key_Return)
        assert not exists(window, 'jumpCoordinateX')
        is_centered(canvas, (75, -30), initial_scale)

        jump_key(window, 'Part')
        assert find_item(window, 'jumpText').hasActiveFocus()
        type_text(window, 'jumpText', 'tp?')
        QTest.qWait(155)
        counter(window, '1 / 3')
        assert editor.sheet_id == 'P1'
        is_centered(canvas, (-60, 0), initial_scale, True)
        key(window, Qt.Key.Key_Return)
        counter(window, '2 / 3')
        assert editor.sheet_id == 'P2' and find_item(window, 'jumpText').hasActiveFocus()
        is_centered(canvas, (60, 0), marked=True)
        capture(window, output, 'schematic-jump-part.png')
        click_item(window, 'jumpPrevious')
        assert editor.sheet_id == 'P1'
        position = canvas.mapToScene(QPointF(35, canvas.height() - 32)).toPoint()
        click(window, position)
        key(window, Qt.Key.Key_P)
        counter(window, '3 / 3')
        is_centered(canvas, (145, 70), marked=True)
        key(window, Qt.Key.Key_N)
        counter(window, '1 / 3')
        key(window, Qt.Key.Key_Escape)
        assert not exists(window, 'jumpText') and canvas.snapshot['jump_point'] is None
        key(window, Qt.Key.Key_N)
        assert editor.tool == 'noconnect'
        key(window, Qt.Key.Key_Escape)

        jump_key(window, 'Net')
        assert find_item(window, 'jumpField').property('currentValue') == 'net'
        type_text(window, 'jumpText', 's*')
        QTest.qWait(155)
        is_centered(canvas, (40, 50), marked=True)
        click_item(window, 'jumpNext')
        is_centered(canvas, (-40, 50), marked=True)
        assert editor.sheet_id == 'P2' and find_item(window, 'jumpField').property('currentValue') == 'net'
        counter(window, '2 / 2')
        capture(window, output, 'schematic-jump-net.png')
        type_text(window, 'jumpText', 'no_net')
        QTest.qWait(155)
        counter(window, '0 / 0')
        assert '未查找到' in find_item(window, 'jumpStatus').property('text') and canvas.snapshot['jump_point'] is None
        key(window, Qt.Key.Key_Escape)
        key(window, Qt.Key.Key_J)
        pick_menu_text(window, '图页')
        click_item(window, 'quickJumpSheet-P1')
        assert editor.sheet_id == 'P1'

        click_item(window, 'pcbTab')
        window.resize(1000, 660)
        QTest.qWait(120)
        editor.setDisplayUnit('mil')
        key(window, Qt.Key.Key_F)
        assert editor.boardFlipped
        board_scale = canvas.viewport()[0]
        key(window, Qt.Key.Key_J)
        assert not exists(window, 'quickJumpNet') and not exists(window, 'quickJumpSheet-P1')
        capture(window, output, 'narrow-pcb-jump-menu.png')
        click_item(window, 'quickJumpPoint')
        type_text(window, 'jumpCoordinateX', '250*4')
        type_text(window, 'jumpCoordinateY', '-500/2', True)
        is_centered(canvas, (25.4, -6.35), board_scale)

        jump_key(window, 'Part')
        assert find_item(window, 'jumpField').property('count') == 3
        choose(window, 'jumpField', 1)
        type_text(window, 'jumpText', 'rx')
        QTest.qWait(155)
        counter(window, '1 / 1')
        is_centered(canvas, (28, 12), board_scale, True)
        panel = frame(window, 'jumpPanel')
        board = frame(window, 'designCanvas')
        assert 8 <= board[0] + board[2] - panel[0] - panel[2] <= 12 and panel[1] == board[1] + 10
        capture(window, output, 'narrow-pcb-jump.png')
        click_item(window, 'jumpDismiss')
        assert not editor.dirty and editor.doc == original and location.read_bytes() == before
        window.close()
        app.processEvents()
    print('GUI: jump submenu and J, coordinate expressions, cross-sheet parts and nets, cyclic keys, native units, narrow layout and OpenGL passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/jump-check'))
