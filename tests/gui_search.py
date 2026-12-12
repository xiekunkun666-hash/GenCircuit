from pathlib import Path
import tempfile

from PySide6.QtCore import QPointF, Qt
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import project, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from tests.gui_library import choose, type_text
from tests.gui_pours import capture, click_item, find_item, key
from tests.gui_workspace import exists, frame, ordered_row
from tests.test_search import search_board


CTRL = Qt.KeyboardModifier.ControlModifier
SHIFT = Qt.KeyboardModifier.ShiftModifier


def open_find(window):
    key(window, Qt.Key.Key_F, CTRL)
    assert find_item(window, 'findText').hasActiveFocus()


def choose_named(window, name, options, expected):
    choice = find_item(window, name)
    target = next(index for index, option in enumerate(options) if option['key'] == expected)
    if choice.property('currentIndex') != target:
        click_item(window, name)
        highlighted = choice.property('highlightedIndex')
        assert highlighted >= 0, (name, expected, highlighted)
        distance = target - highlighted
        for _ in range(abs(distance)):
            key(window, Qt.Key.Key_Down if distance > 0 else Qt.Key.Key_Up)
        assert choice.property('highlightedIndex') == target, (name, expected, choice.property('highlightedIndex'))
        key(window, Qt.Key.Key_Return)
    assert find_item(window, name).property('currentValue') == expected


def edit_menu_order(window):
    click_item(window, 'menu-编辑')
    names = ('arrayObjectsMenu', 'editFindMenu', 'editSimilarMenu', 'editLocateMenu')
    tops = [frame(window, name)[1] for name in names]
    assert tops == sorted(tops) and len(set(tops)) == len(tops)
    key(window, Qt.Key.Key_Escape)


def run(output=None):
    app = create_application()
    with tempfile.TemporaryDirectory() as folder:
        location = Path(folder) / 'find-demo.gcp'
        before, _ = storage.save(location, search_board())
        engine, editor = create_window(location)
        window = engine.rootObjects()[0]
        canvas = window.findChild(DesignCanvas, 'designCanvas')
        assert QTest.qWaitForWindowExposed(window, 4000)
        assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
        QTest.qWait(140)

        toolbar = ['editRedo', 'arrayButton', 'similarButton', 'filterButton', 'findButton', 'zoomIn']
        ordered_row(window, toolbar)
        edit_menu_order(window)

        open_find(window)
        choose_named(window, 'findField', editor.findFields, 'ref')
        choose_named(window, 'findScope', editor.findScopes, 'project')
        click_item(window, 'findGroup-2')
        click_item(window, 'findWildcard')
        type_text(window, 'findText', 'r?')
        capture(window, output, 'schematic-find.png')
        click_item(window, 'findAll')
        assert editor.findResult['count'] == 3 and window.property('bottomPage') == 'search'
        assert editor.selected == ('part', 'R1')
        click_item(window, 'searchResult-1')
        assert (editor.sheet_id, editor.selected, editor.findIndex) == ('IO', ('part', 'R2'), 1)
        capture(window, output, 'schematic-results.png')
        click_item(window, 'searchNext')
        assert editor.selected == ('part', 'R3')
        click_item(window, 'searchPrevious')
        assert editor.selected == ('part', 'R2')

        click_item(window, 'searchOpenReplace')
        type_text(window, 'findReplacement', 'R99')
        click_item(window, 'replaceAll')
        assert editor.doc == before and '位号不能重复' in find_item(window, 'findDialogMessage').property('text')
        type_text(window, 'findReplacement', 'R20')
        capture(window, output, 'schematic-replace.png')
        click_item(window, 'replaceCurrent')
        assert editor.item('part', 'R20') is not None and editor.findResult['count'] == 2
        assert editor.selected == ('part', 'R20')
        click_item(window, 'findDismiss')
        key(window, Qt.Key.Key_Z, CTRL)
        assert editor.doc == before and editor.findResult['stale']
        key(window, Qt.Key.Key_Y, CTRL)
        assert editor.item('part', 'R20') is not None

        open_find(window)
        click_item(window, 'replaceTab')
        click_item(window, 'findWildcard')
        choose_named(window, 'findField', editor.findFields, 'value')
        type_text(window, 'findText', '330R')
        type_text(window, 'findReplacement', '470R')
        click_item(window, 'findAll')
        assert editor.findResult['replaceable'] == 3
        click_item(window, 'replaceAll')
        assert editor.item('part', 'R3')['value'] == '470R'
        assert editor.item('part', 'R1', 'P1')['value'] == '470R'
        click_item(window, 'findDismiss')

        click_item(window, 'closeSearchDock')
        marker = canvas.mapToScene(QPointF(*canvas.screen(editor.item('part', 'R3')['at']))).toPoint()
        QTest.mouseClick(window, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, marker, 35)
        QTest.qWait(110)
        click_item(window, 'objectSimilarMenu')
        assert find_item(window, 'similarMatch-symbol').property('currentValue') == 'eq'
        assert find_item(window, 'similarValue-symbol').property('text') == 'resistor'
        capture(window, output, 'schematic-similar.png')
        click_item(window, 'similarFindAll')
        assert set(editor.selection) == {('part', 'R20'), ('part', 'R3')}
        assert find_item(window, 'property-batch-value').property('text') == '470R'

        open_find(window)
        choose_named(window, 'findScope', editor.findScopes, 'selection')
        choose_named(window, 'findField', editor.findFields, 'ref')
        click_item(window, 'findRegex')
        type_text(window, 'findText', '^R[0-9]+$')
        click_item(window, 'replaceTab')
        click_item(window, 'findAll')
        assert editor.findResult['count'] == 2
        click_item(window, 'findNext')
        assert editor.selected == ('part', 'R20')
        type_text(window, 'findReplacement', 'X2')
        click_item(window, 'replaceCurrent')
        assert editor.findResult['count'] == 1 and not editor.findResult['stale']
        assert editor._find_query['objects'] == [('part', 'X2'), ('part', 'R3')]
        click_item(window, 'findDismiss')

        click_item(window, 'syncButton')
        click_item(window, 'syncApply')
        window.resize(1000, 660)
        QTest.qWait(180)
        ordered_row(window, toolbar)
        edit_menu_order(window)
        key(window, Qt.Key.Key_F, CTRL)
        assert find_item(window, 'similarKind').property('currentValue') == 'placement'
        choose_named(window, 'similarKind', editor.findKinds, 'track')
        choose(window, 'similarMatch-layer', 1)
        type_text(window, 'similarValue-layer', 'F.Cu')
        capture(window, output, 'narrow-pcb-find.png')
        click_item(window, 'similarFindAll')
        assert set(editor.selection) == {('track', 'T1'), ('track', 'T2')}
        assert editor.findResult['count'] == 2
        capture(window, output, 'narrow-pcb-results.png')
        assert frame(window, 'searchResults')[2] >= 990
        type_text(window, 'property-batch-width', '0.65', True)
        assert [track['width'] for track in editor.doc['pcb']['tracks']] == [0.65, 0.65, 0.5]
        assert editor.findResult['stale']
        key(window, Qt.Key.Key_Z, CTRL)
        assert editor.item('track', 'T1')['width'] == 0.5
        key(window, Qt.Key.Key_Y, CTRL)
        assert editor.item('track', 'T1')['width'] == 0.65

        click_item(window, 'searchEdit')
        assert find_item(window, 'similarValue-layer').property('text') == 'F.Cu'
        click_item(window, 'similarFindAll')
        click_item(window, 'searchResult-0')
        key(window, Qt.Key.Key_F, CTRL | SHIFT)
        assert find_item(window, 'similarKind').property('currentValue') == 'track'
        assert find_item(window, 'similarValue-net').property('text') == 'VCC'
        click_item(window, 'similarCancel')
        key(window, Qt.Key.Key_S, CTRL)
        assert not editor.dirty
        saved, _ = storage.load(location)
        assert saved == editor.doc and saved['revision'] == before['revision'] + 1
        assert not any(issue['severity'] == 'error' for issue in project.check(saved, 'pcb')['pcb'])
        window.close()
        app.processEvents()

        reopened, fresh = create_window(location)
        window = reopened.rootObjects()[0]
        assert QTest.qWaitForWindowExposed(window, 4000)
        assert fresh.item('part', 'X2', 'IO')['value'] == '470R'
        click_item(window, 'pcbTab')
        assert fresh.item('track', 'T1')['width'] == 0.65 and not exists(window, 'bottom-search')
        window.close()
        app.processEvents()
    print('GUI: both search dialogs, toolbar and menus, across-sheet lookup, replace rollback, similar selection, batch properties, undo, reopen, and compact OpenGL workspace passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/find-check'))
