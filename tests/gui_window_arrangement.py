from pathlib import Path
import tempfile

from PySide6.QtCore import QCoreApplication, QPoint, QPointF, Qt
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import project, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from gencircuit.demo import led_demo
from tests.gui_library import pick_menu_text, type_text
from tests.gui_pours import capture, click, click_item, click_world, find_item, key
from tests.gui_preview import export_png, scroll_at
from tests.gui_workspace import exists, frame
from tests.test_library import example_ops


def center(window, name):
    item = find_item(window, name)
    return item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()


def tab_menu(window, name):
    QTest.mouseClick(window, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, center(window, name), 30)
    QTest.qWait(100)


def arrange(window, name):
    click_item(window, 'menu-视图')
    pick_menu_text(window, '窗口排列')
    click_item(window, name)


def drag(window, start, end):
    QTest.mousePress(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start, 30)
    for index in range(1, 5):
        QTest.mouseMove(window, start + (end - start) * (index / 4), 40)
    QTest.mouseRelease(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end, 45)
    QTest.qWait(120)


def reference_click(window, name, point):
    canvas = find_item(window, 'referenceCanvas-' + name)
    scene = canvas.snapshot
    origin_x, origin_y = scene['origin']
    position = QPointF(origin_x + point[0] * scene['scale'] * scene.get('x_direction', 1), origin_y + point[1] * scene['scale'])
    assert 0 <= position.x() < canvas.width() and 0 <= position.y() < canvas.height()
    click(window, canvas.mapToScene(position).toPoint())


def open_library(window, kind, identity):
    if window.property('bottomPage') != 'projectLibrary':
        click_item(window, 'bottom-projectLibrary')
    click_item(window, 'projectLibraryTab-' + kind)
    click_item(window, f'project-library-row-{kind}-{identity}')
    click_item(window, 'projectLibraryEdit')


def arrangement_keys(window, last):
    for button in (Qt.Key.Key_V, Qt.Key.Key_W, last):
        key(window, button)


def mixed_workspace(app, window, editor, directory, output):
    layout = editor.documentLayout
    window.resize(1420, 900)
    QTest.qWait(160)
    open_library(window, 'symbol', 'PigtailSymbol')
    open_library(window, 'footprint', 'ProbeLands')
    if window.property('bottomPage'):
        key(window, Qt.Key.Key_S)
    click_item(window, 'pcbTab')
    click_item(window, 'pcbPreviewButton')
    click_item(window, 'toolbarPreview2D')
    click_item(window, 'menu-视图')
    click_item(window, 'menuPreview3D')
    click_item(window, 'documentTabList')
    pick_menu_text(window, 'P1 · 原理图')
    click_item(window, 'documentTabList')
    pick_menu_text(window, '3D 预览')
    assert (layout.active, editor.activeDesignDocument) == ('preview:3d', 'sheet:P1')
    arrange(window, 'tileAll')
    assert window.property('splitMode') and len(layout.frames(800, 600)['groups']) == 7
    assert exists(window, 'referenceCanvas-symbol:PigtailSymbol') and exists(window, 'referenceCanvas-footprint:ProbeLands')
    assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL

    symbol = find_item(window, 'referenceCanvas-symbol:PigtailSymbol')
    scale = symbol.rulerViewport['scale']
    reference_click(window, 'symbol:PigtailSymbol', (-40, -10))
    assert editor.library_editor.active == ('symbol', 'PigtailSymbol') and editor.library_editor.selected == ('pins', 'SIG')
    key(window, Qt.Key.Key_R)
    assert editor.library_editor.entry()['pins'][0]['rotation'] == 90
    reference_click(window, 'footprint:ProbeLands', (-2.5, 0))
    assert editor.library_editor.selected == ('pads', 'SIG')
    symbol = find_item(window, 'referenceCanvas-symbol:PigtailSymbol')
    assert symbol.snapshot['terminals'][0][0]['rotation'] == 90
    key(window, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert symbol.snapshot['terminals'][0][0]['rotation'] == 0
    scroll_at(window, symbol, (symbol.width() / 2, symbol.height() / 2), 120)
    drawing = find_item(window, 'libraryCanvas')
    assert layout.active == 'symbol:PigtailSymbol' and drawing.rulerViewport['scale'] > scale
    symbol_camera = drawing.frame()
    reference_click(window, 'sheet:P1', editor.parts_by_ref['R1']['at'])
    assert editor.view == 'schematic' and editor.selected == ('part', 'R1')

    face = find_item(window, 'boardFaceCanvas')
    orbit = find_item(window, 'boardOrbitCanvas')
    orbit_rotation = orbit.render_state[2]
    face_scale = face.rulerViewport['scale']
    scroll_at(window, face, (face.width() / 2, face.height() / 2), 120)
    assert layout.active == 'preview:2d' and face.rulerViewport['scale'] > face_scale
    assert editor.selected == ('part', 'R1') and orbit.render_state[2] == orbit_rotation
    preview_2d = find_item(window, 'boardPreview')
    key(window, Qt.Key.Key_F, Qt.KeyboardModifier.ShiftModifier)
    assert face.rulerViewport['xDirection'] == -1
    type_text(window, 'previewBackground', '#132033', True)
    assert preview_2d.property('backgroundColor') == '#132033'
    image_2d = export_png(app, window, directory, 'split-2d.png')
    type_text(window, 'previewBackground', '#16253b')
    click(window, center(window, 'boardOrbitCanvas'))
    assert layout.active == 'preview:3d' and editor.activeDesignDocument == 'sheet:P1'
    preview_3d = find_item(window, 'boardPreview')
    assert preview_3d.property('backgroundColor') == '#0a0e16' and not preview_3d.property('glError')
    assert preview_2d.property('backgroundColor') == '#16253b'
    type_text(window, 'previewLayerGap', '1.5', True)
    assert orbit.render_state[4] == 1.5 and preview_2d.property('layerGap') == 0
    image_3d = export_png(app, window, directory, 'split-3d.png')
    assert image_2d != image_3d and preview_2d.property('canvasFocused') is False
    capture(window, output, 'mixed-workspace.png')

    drag(window, center(window, 'libraryTab-symbol-PigtailSymbol'), center(window, 'previewTab-2d'))
    assert layout.active == 'symbol:PigtailSymbol' and find_item(window, 'libraryCanvas').frame() == symbol_camera
    assert not exists(window, 'boardFaceCanvas') and exists(window, 'boardOrbitCanvas')
    click_item(window, 'paneTabs-symbol:PigtailSymbol')
    pick_menu_text(window, '2D 预览')
    assert layout.active == 'preview:2d' and face.rulerViewport['xDirection'] == -1
    arrangement_keys(window, Qt.Key.Key_T)
    assert len(layout.frames(800, 600)['groups']) == 7
    click_item(window, 'schematicTab')
    key(window, Qt.Key.Key_W)
    assert editor.tool == 'wire'
    key(window, Qt.Key.Key_Escape)
    arrangement_keys(window, Qt.Key.Key_H)
    assert len({row['y'] for row in layout.frames(800, 600)['groups']}) == 7
    click_item(window, 'pcbTab')
    arrangement_keys(window, Qt.Key.Key_V)
    assert editor.tool == 'select' and len({row['x'] for row in layout.frames(800, 600)['groups']}) == 7
    arrangement_keys(window, Qt.Key.Key_M)
    assert not window.property('splitMode') and editor.tool == 'select'
    key(window, Qt.Key.Key_V)
    QTest.qWait(1480)
    assert editor.tool == 'via'
    key(window, Qt.Key.Key_Escape)
    arrange(window, 'tileAll')
    window.resize(1000, 660)
    QTest.qWait(160)
    click_item(window, 'orbitCompactViews')
    pick_menu_text(window, '顶面')
    assert orbit.viewName == 'top' and layout.active == 'preview:3d'
    assert frame(window, 'paneTabs-preview:3d')[0] + frame(window, 'paneTabs-preview:3d')[2] <= window.width()
    capture(window, output, 'mixed-narrow.png')

    tab_menu(window, 'sheetTab-Aux')
    click_item(window, 'closeDocumentTab')
    assert 'sheet:Aux' not in layout.tabKeys and 'Aux' in editor.pages and layout.active == 'preview:3d'
    click_item(window, 'nav-tab-0')
    click_item(window, 'nav-item-Aux')
    assert layout.active == 'sheet:Aux' and editor.currentSheet == 'Aux'
    QTest.mouseDClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center(window, 'sheetTab-Aux'), 30)
    QTest.qWait(120)
    assert 'sheet:Aux' not in layout.tabKeys and 'Aux' in editor.pages
    tab_menu(window, 'previewTab-3d')
    click_item(window, 'closeOtherDocumentTabs')
    assert layout.tabKeys == ['preview:3d'] and not window.property('splitMode')
    click_item(window, 'documentTabList')
    capture(window, output, 'tab-list.png')
    click_item(window, 'listCloseAllTabs')
    assert not layout.tabKeys and exists(window, 'emptyWorkspace')
    capture(window, output, 'empty-workspace.png')
    click_item(window, 'nav-item-pcb')
    assert layout.tabKeys == ['pcb'] and editor.view == 'pcb'
    click_item(window, 'nav-item-P1')
    assert layout.tabKeys == ['pcb', 'sheet:P1'] and editor.currentSheet == 'P1'


def run(output=None):
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    app = create_application()
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / 'split.gcp'
        source = project.apply(led_demo(), [{'op': 'sheet.add', 'id': 'Aux', 'name': '测试图页'},
                                           *(op for op in example_ops() if op['op'] in ('library.symbol.add', 'library.footprint.add'))])
        original, _ = storage.save(target, source)
        payload = target.read_bytes()
        engine, editor = create_window(target)
        window = engine.rootObjects()[0]
        assert QTest.qWaitForWindowExposed(window, 4000)
        assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
        canvas = window.findChild(DesignCanvas, 'designCanvas')
        QTest.qWait(150)

        tab_menu(window, 'pcbTab')
        capture(window, output, 'tab-menu.png')
        click_item(window, 'splitVertical')
        assert window.property('splitMode') and editor.view == 'pcb'
        left = frame(window, 'splitPane-sheet:P1')
        right = frame(window, 'splitPane-pcb')
        assert left[0] + left[2] < right[0] and left[1] == right[1]
        assert find_item(window, 'referenceCanvas-sheet:P1').snapshot['sheet']['id'] == 'P1'
        assert find_item(window, 'schematicTab').property('text') == 'P1 · 原理图'
        assert find_item(window, 'sheetTab-Aux').property('text') == 'Aux · 测试图页'
        capture(window, output, 'schematic-pcb.png')

        grip = center(window, 'workspaceGrip-root')
        drag(window, grip, grip + QPoint(64, 0))
        assert abs(frame(window, 'splitPane-sheet:P1')[2] - left[2] - 64) <= 2
        click_item(window, 'zoomIn')
        pcb_camera = canvas.viewport()
        reference_click(window, 'sheet:P1', editor.parts_by_ref['R1']['at'])
        assert editor.view == 'schematic' and editor.selected == ('part', 'R1')
        assert find_item(window, 'referenceCanvas-pcb').snapshot['scale'] == pcb_camera[0]
        click_item(window, 'menu-设计')
        click_item(window, 'crossProbeMenu')
        assert editor.view == 'pcb' and editor.selected == ('placement', 'R1')
        assert canvas.viewport()[0] == pcb_camera[0]
        assert canvas.viewport()[1:] == tuple(editor.item('placement', 'R1')['at'])
        prior_rotation = editor.item('placement', 'R1')['rotation']
        key(window, Qt.Key.Key_R)
        assert editor.item('placement', 'R1')['rotation'] != prior_rotation
        key(window, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        assert editor.doc == original
        click_item(window, 'menu-设计')
        click_item(window, 'crossProbeMenu')
        assert editor.view == 'schematic' and editor.selected == ('part', 'R1')

        drag(window, center(window, 'sheetTab-Aux'), center(window, 'pcbTab'))
        assert editor.currentSheet == 'Aux' and editor.view == 'schematic'
        assert frame(window, 'splitPane-sheet:Aux')[0] > left[0] + left[2]
        click_item(window, 'paneTabs-sheet:Aux')
        pick_menu_text(window, 'PCB1')
        assert editor.view == 'pcb'
        tab_menu(window, 'sheetTab-Aux')
        click_item(window, 'splitHorizontal')
        assert frame(window, 'splitPane-sheet:Aux')[1] > frame(window, 'splitPane-pcb')[1]
        reference_click(window, 'sheet:P1', editor.parts_by_ref['R1']['at'])
        key(window, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
        click_item(window, 'sheetTab-Aux')
        key(window, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
        assert editor.tool == 'paste'
        click_world(window, canvas, (0, 0))
        assert [part['ref'] for part in editor.get_sheet()['parts']] == ['R2']
        key(window, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        assert editor.doc == original

        arrange(window, 'tileHorizontal')
        assert frame(window, 'splitPane-pcb')[1] < frame(window, 'splitPane-sheet:P1')[1] < frame(window, 'splitPane-sheet:Aux')[1]
        capture(window, output, 'horizontal.png')
        arrange(window, 'tileAll')
        top_first, top_second, bottom = (frame(window, 'splitPane-' + name) for name in ('pcb', 'sheet:P1', 'sheet:Aux'))
        assert top_first[0] < top_second[0] and top_first[1] == top_second[1] < bottom[1]
        assert find_item(window, 'referenceCanvas-pcb').snapshot['doc'] == editor.doc
        capture(window, output, 'all-tiles.png')
        window.resize(1000, 660)
        QTest.qWait(160)
        assert all(frame(window, name)[0] + frame(window, name)[2] <= window.width() for name in ('splitPane-pcb', 'splitPane-sheet:P1', 'splitPane-sheet:Aux'))
        arrange(window, 'tileVertical')
        assert frame(window, 'splitPane-pcb')[0] < frame(window, 'splitPane-sheet:P1')[0] < frame(window, 'splitPane-sheet:Aux')[0]
        arrange(window, 'mergeWindows')
        assert not window.property('splitMode') and editor.currentSheet == 'Aux'
        assert editor.doc == original and not editor.dirty
        click_item(window, 'menu-视图')
        pick_menu_text(window, '顶部工具栏')
        assert not window.property('showToolbar')
        click_item(window, 'menu-视图')
        pick_menu_text(window, '顶部工具栏')
        assert window.property('showToolbar')
        mixed_workspace(app, window, editor, Path(folder), output)
        assert editor.doc == original and not editor.dirty and target.read_bytes() == payload
        window.close()
        app.processEvents()
    print('GUI: mixed schematic, PCB, library and preview panes; independent views and PNGs; tab dragging, shortcuts, close and reopen passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/window-arrangement'))
