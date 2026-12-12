from pathlib import Path
import tempfile

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from gencircuit.demo import led_demo
from gencircuit.panel_layout import PanelLayout
from tests.gui_library import pick_menu_text
from tests.gui_pours import capture, click_item, enter_text, find_item, key
from tests.gui_window_arrangement import center, drag, tab_menu
from tests.gui_workspace import exists, frame
from tests.test_panel_layout import group_for


def dock_position(window, x, y):
    left, top, _, _ = frame(window, 'dockWorkspace')
    return QPoint(round(left + x), round(top + y))


def float_id(layout, panel):
    identity = group_for(layout, panel)['key']
    assert identity.startswith('float-'), (panel, identity)
    return identity


def along(window, name, x, y):
    left, top, width, height = frame(window, name)
    return QPoint(round(left + width * x), round(top + height * y))


def drop(window, start, end, preview=None):
    QTest.mousePress(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start, 30)
    try:
        for index in range(1, 6):
            QTest.mouseMove(window, start + (end - start) * (index / 5), 45)
        QTest.qWait(90)
        if preview:
            preview()
    finally:
        QTest.mouseRelease(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end, 30)
        QTest.qWait(100)


def checked_panel(window, panel, checked):
    click_item(window, 'menu-视图')
    pick_menu_text(window, '面板')
    choice = find_item(window, 'view-panel-' + panel)
    assert choice.property('checked') == checked, (panel, checked)
    click_item(window, 'view-panel-' + panel)


def inside(window, container, *items):
    left, top, width, height = frame(window, container)
    for name in items:
        x, y, wide, high = frame(window, name)
        assert wide > 0 and high > 0, (name, wide, high)
        assert left <= x and x + wide <= left + width + 1, (name, x, wide, left, width)
        assert top <= y and y + high <= top + height + 1, (name, y, high, top, height)


def run(output=None):
    app = create_application()
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / 'panels.gcp'
        settings_path = str(Path(folder) / 'panels.ini')
        settings = QSettings(settings_path, QSettings.Format.IniFormat)
        original, _ = storage.save(target, led_demo())
        engine, editor = create_window(target, settings=settings)
        window = engine.rootObjects()[0]
        assert QTest.qWaitForWindowExposed(window, 4000)
        assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
        layout = engine.findChild(PanelLayout)
        canvas = window.findChild(DesignCanvas, 'designCanvas')
        QTest.qWait(170)

        key(window, Qt.Key.Key_S)
        assert window.property('bottomPage') == 'library'
        grip = center(window, 'bottomGrip')
        initial_size = group_for(layout, 'library')['size']
        drag(window, grip, grip - QPoint(0, 30))
        assert group_for(layout, 'library')['size'] == initial_size + 30
        enter_text(window, 'librarySearch', 'testpoint')
        search_field = find_item(window, 'librarySearch')
        query = search_field.property('text')
        assert query.casefold() == 'testpoint'

        def live_library():
            assert search_field is find_item(window, 'librarySearch')
            assert frame(window, 'libraryTable')[1] < frame(window, 'bottomPanel')[1]

        drop(window, center(window, 'bottom-library'), dock_position(window, 620, 172), live_library)
        library = float_id(layout, 'library')
        outer = 'floatingDock-' + library
        before = frame(window, outer)
        assert search_field is find_item(window, 'librarySearch')
        assert search_field.property('text') == query
        assert find_item(window, 'symbolPreview').property('symbol') == 'testpoint'
        assert window.findChild(DesignCanvas, 'designCanvas') is canvas

        caption = center(window, 'dock-caption-' + library)
        drag(window, caption, caption + QPoint(68, 42))
        moved = frame(window, outer)
        assert moved[:2] == (before[0] + 68, before[1] + 42), (before, moved)
        corner = center(window, 'dock-resize-' + library + '-se')
        drag(window, corner, corner - QPoint(300, 94))
        assert frame(window, outer)[2:] == (230, 300)
        inside(window, outer, 'librarySearch', 'libraryCompactCategory', 'libraryPlace', 'libraryTable', 'symbolPreview', 'footprintPreview')
        capture(window, output, 'compact-floating-library.png')
        for edge, shift in (('w', (-12, 0)), ('n', (0, -12)), ('nw', (-12, -12)), ('ne', (12, -12)),
                            ('e', (12, 0)), ('se', (12, 12)), ('s', (0, 12)), ('sw', (-12, 12))):
            left, top, width, height = frame(window, outer)
            handle = center(window, 'dock-resize-' + library + '-' + edge)
            drag(window, handle, handle + QPoint(*shift))
            assert frame(window, outer) == (left + min(0, shift[0]), top + min(0, shift[1]),
                                            width + abs(shift[0]), height + abs(shift[1])), edge

        drag(window, center(window, 'bottom-log'), dock_position(window, 1020, 154))
        log = float_id(layout, 'log')
        assert group_for(layout, 'log')['rank'] > group_for(layout, 'library')['rank']
        click_item(window, 'librarySearch')
        assert group_for(layout, 'log')['rank'] < group_for(layout, 'library')['rank']

        def merge_preview():
            assert frame(window, 'dockSnapPreview') == frame(window, outer)

        drop(window, center(window, 'dock-caption-' + log), along(window, outer, 0.43, 0.30), merge_preview)
        assert group_for(layout, 'log')['tabs'] == ['library', 'log']
        assert exists(window, 'noticeLog') and not exists(window, 'librarySearch')
        drag(window, center(window, library + '-log'), along(window, library + '-library', 0.18, 0.5))
        assert group_for(layout, 'library')['tabs'] == ['log', 'library']
        click_item(window, library + '-library')
        assert search_field.property('text') == query and exists(window, 'librarySearch')
        capture(window, output, 'merged-panels.png')

        drag(window, center(window, library + '-library'), dock_position(window, 1000, 196))
        separated = float_id(layout, 'library')
        assert separated != library and exists(window, 'noticeLog')
        _, _, wide, high = frame(window, 'dockWorkspace')

        def right_preview():
            x, _, width, _ = frame(window, 'dockSnapPreview')
            assert x + width == wide and width == 90
            capture(window, output, 'snap-right.png')

        drop(window, center(window, 'dock-caption-' + separated), dock_position(window, wide - 12, high * 0.55), right_preview)
        assert group_for(layout, 'library')['key'] == 'right'
        inside(window, 'inspectorDock', 'libraryPlace', 'librarySearch', 'symbolPreview')

        def left_preview():
            assert frame(window, 'dockSnapPreview')[0] == frame(window, 'dockWorkspace')[0]
            assert frame(window, 'dockSnapPreview')[2] == 90
            capture(window, output, 'snap-left.png')

        drop(window, center(window, 'dock-caption-' + library), dock_position(window, 24, high * 0.56), left_preview)
        assert group_for(layout, 'log')['key'] == 'left' and exists(window, 'noticeLog')
        drag(window, center(window, 'nav-tab-3'), along(window, 'nav-tab-0', 0.16, 0.5))
        assert group_for(layout, 'objects')['tabs'][:4] == ['objects', 'sheets', 'nets', 'parts']

        def bottom_preview():
            assert frame(window, 'dockSnapPreview')[3] == 90
            capture(window, output, 'snap-bottom.png')

        drop(window, center(window, 'right-library'), dock_position(window, wide * 0.6, high - 42), bottom_preview)
        assert group_for(layout, 'library')['key'] == 'bottom'
        assert window.property('bottomPage') == 'library'
        click_item(window, 'bottom-checks')
        assert editor.drawerOpen and exists(window, 'issuesList')
        drag(window, center(window, 'bottom-checks'), dock_position(window, 710, 100))
        checks = float_id(layout, 'checks')
        assert editor.drawerOpen and exists(window, 'issuesList')
        click_item(window, 'dock-close-' + checks)
        assert not editor.drawerOpen and not exists(window, 'issuesList')
        checked_panel(window, 'checks', False)
        assert editor.drawerOpen and exists(window, 'issuesList')
        checked_panel(window, 'checks', True)
        assert not editor.drawerOpen

        drop(window, center(window, 'bottom-projectLibrary'), dock_position(window, wide - 16, high * 0.51))
        assert group_for(layout, 'projectLibrary')['key'] == 'right'
        inside(window, 'inspectorDock', 'projectLibraryTab-device', 'projectLibraryTab-footprint', 'projectLibraryNew',
               'projectLibrarySearch', 'projectLibraryPlace', 'projectLibraryList')
        click_item(window, 'projectLibraryTab-symbol')
        capture(window, output, 'project-library-side.png')

        click_item(window, 'findButton')
        enter_text(window, 'findText', 'R1')
        click_item(window, 'findAll')
        assert editor.findResult['count'] >= 1 and window.property('bottomPage') == 'search'
        drag(window, center(window, 'bottom-search'), dock_position(window, 1000, 120))
        search = float_id(layout, 'search')
        drag(window, center(window, 'dock-caption-' + search), dock_position(window, 30, high * 0.42))
        assert group_for(layout, 'search')['key'] == 'left'
        inside(window, 'panel-search', 'searchPrevious', 'searchNext', 'searchSelect', 'searchEdit', 'searchResult-0')
        click_item(window, 'searchResult-0')
        assert canvas.hasActiveFocus()
        capture(window, output, 'search-side.png')

        tab_menu(window, 'pcbTab')
        click_item(window, 'splitVertical')
        assert window.property('splitMode') and editor.view == 'pcb'
        drag(window, center(window, 'right-filters'), dock_position(window, 965, 316))
        filters = float_id(layout, 'filters')
        click_item(window, 'filter-track')
        assert not editor.can_pick('track')
        click_item(window, 'filter-track')
        assert editor.can_pick('track')
        assert exists(window, 'splitPane-sheet:P1') and exists(window, 'splitPane-pcb')
        window.resize(1000, 660)
        QTest.qWait(175)
        inside(window, 'dockWorkspace', 'floatingDock-' + filters, 'splitPane-sheet:P1', 'splitPane-pcb')
        capture(window, output, 'split-narrow.png')

        state = layout.state
        assert 'checks' in state['hidden'] and editor.doc == original and not editor.dirty
        settings.sync()
        window.close()
        app.processEvents()

        reopened, fresh = create_window(target, settings=QSettings(settings_path, QSettings.Format.IniFormat))
        window = reopened.rootObjects()[0]
        assert QTest.qWaitForWindowExposed(window, 4000)
        QTest.qWait(120)
        assert reopened.findChild(PanelLayout).state == state
        assert exists(window, 'floatingDock-' + filters) and not exists(window, 'floatingDock-' + checks)
        assert fresh.doc == original and not fresh.dirty
        click_item(window, 'menu-视图')
        click_item(window, 'resetPanelLayout')
        assert reopened.findChild(PanelLayout).state == PanelLayout().state
        assert not exists(window, 'floatingDock-' + filters) and exists(window, 'nav-tab-0')
        assert window.property('bottomPage') == ''
        window.close()
        app.processEvents()
    print('GUI: panel dragging, live content, sizing, z-order, merge, split, three snap edges, menu visibility, narrow split view, and persisted layout passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/panel-layout'))
