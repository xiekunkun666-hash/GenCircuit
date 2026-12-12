from pathlib import Path
import tempfile

from PySide6.QtCore import QPointF, Qt
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import arrange, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from gencircuit.demo import led_demo
from tests.gui_library import pick_menu_text, type_text
from tests.gui_pours import capture, click_item, click_world, key
from tests.gui_workspace import exists, ordered_row


def select_parts(window, canvas, editor, kind, refs):
    for index, ref in enumerate(refs):
        position = canvas.mapToScene(QPointF(*canvas.screen(editor.item(kind, ref)['at']))).toPoint()
        modifiers = Qt.KeyboardModifier.ShiftModifier if index else Qt.KeyboardModifier.NoModifier
        QTest.mouseClick(window, Qt.MouseButton.LeftButton, modifiers, position, 35)
        QTest.qWait(80)
    assert editor.selection == tuple((kind, ref) for ref in refs), editor.selection


def feature(editor, kind, ref, axis, side):
    limits = arrange.bounds(editor.view, kind, editor.item(kind, ref), editor.catalog, editor.pages)
    return arrange.feature(limits, axis, side)


def run(output=None):
    app = create_application()
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / 'arrangement-demo.gcp'
        original, _ = storage.save(target, led_demo())
        engine, editor = create_window(target)
        window = engine.rootObjects()[0]
        assert QTest.qWaitForWindowExposed(window, 4000)
        assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
        QTest.qWait(150)
        canvas = window.findChild(DesignCanvas, 'designCanvas')
        ordered_row(window, ['rotateButton', 'alignButton', 'distributeButton', 'pdfButton'])
        select_parts(window, canvas, editor, 'part', ('J1', 'R1', 'D1'))
        click_item(window, 'menu-布局')
        pick_menu_text(window, '对齐')
        click_item(window, 'layoutAlign-top')
        levels = [feature(editor, 'part', ref, 1, 'start') for ref in ('J1', 'R1', 'D1')]
        assert max(levels) - min(levels) < 1e-6
        capture(window, output, 'schematic-arranged.png')
        key(window, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        assert editor.doc == original
        key(window, Qt.Key.Key_H, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        heights = [feature(editor, 'part', ref, 1, 'center') for ref in ('J1', 'R1', 'D1')]
        assert max(heights) - min(heights) < 1e-6
        key(window, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        click_item(window, 'pcbTab')
        click_item(window, 'zoomFit')
        select_parts(window, canvas, editor, 'placement', ('J1', 'R1'))
        click_item(window, 'alignButton')
        click_item(window, 'layoutEdgeReference')
        assert window.property('edgeReference')
        click_item(window, 'alignButton')
        click_item(window, 'layoutAlign-top')
        assert window.property('pendingAlignment') == 'top'
        key(window, Qt.Key.Key_Escape)
        assert not window.property('pendingAlignment') and editor.doc == original
        key(window, Qt.Key.Key_O, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        click_world(window, canvas, editor.item('placement', 'D1')['at'])
        assert not window.property('pendingAlignment') and editor.dirty
        levels = [feature(editor, 'placement', ref, 1, 'start') for ref in ('J1', 'R1', 'D1')]
        assert max(levels) - min(levels) < 1e-6
        assert editor.item('placement', 'D1')['at'] == [35, 11.73]
        click_item(window, 'distributeButton')
        click_item(window, 'layoutDistribute-horizontal-edge-step')
        assert exists(window, 'layoutSpacing')
        type_text(window, 'layoutSpacing', '4.5')
        capture(window, output, 'layout-spacing.png')
        click_item(window, 'applyLayoutSpacing')
        assert not exists(window, 'layoutSpacing')
        gap = feature(editor, 'placement', 'R1', 0, 'start') - feature(editor, 'placement', 'J1', 0, 'end')
        assert abs(gap - 4.5) < 1e-6
        key(window, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        key(window, Qt.Key.Key_Y, Qt.KeyboardModifier.ControlModifier)
        assert abs(feature(editor, 'placement', 'R1', 0, 'start') - feature(editor, 'placement', 'J1', 0, 'end') - 4.5) < 1e-6
        click_item(window, 'fileSave')
        assert not editor.dirty and storage.load(target)[0] == editor.doc
        window.close()
        app.processEvents()
    print('GUI: schematic menu and shortcuts, PCB reference picking, spacing, undo/redo and saved coordinates passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/release-0.9.0'))
